import re
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser

AGENT = "ClientDesk"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Safari/605.1.15 ClientDesk/1.0"
)
MAX_PAGES = 6
MAX_BYTES = 1_500_000
PAGE_CHARS = 5000
TOTAL_CHARS = 24000
TIMEOUT = 12

# Earlier words win when there are more candidate pages than MAX_PAGES allows.
KEYWORDS = (
    "about",
    "who-we-are",
    "mission",
    "company",
    "product",
    "solution",
    "service",
    "platform",
    "what-we-do",
    "contact",
    "team",
    "leadership",
    "story",
    "industries",
)
SKIP_EXT = (
    ".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".zip",
    ".mp4", ".mp3", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
)
SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "iframe", "canvas"}
BLOCK_TAGS = {
    "p", "div", "section", "article", "li", "ul", "ol", "br", "tr", "td", "th",
    "h1", "h2", "h3", "h4", "h5", "h6", "header", "footer", "nav", "main", "aside",
    "address", "blockquote", "dd", "dt", "figcaption",
}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+|00)\d[\d\s().-]{6,18}\d")
NOISE_EMAIL = ("sentry", "wixpress", "example.", "domain.", "@2x", "yourname", "email@", "user@")


class SiteError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.links = []
        self.mailto = []
        self.tel = []
        self.title = ""
        self.description = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in SKIP_TAGS:
            self._skip += 1
            return
        if tag == "title":
            self._in_title = True
        if tag == "meta":
            name = (attrs.get("name") or attrs.get("property") or "").lower()
            if name in {"description", "og:description"} and not self.description:
                self.description = (attrs.get("content") or "").strip()
        if tag == "a":
            href = (attrs.get("href") or "").strip()
            low = href.lower()
            if low.startswith("mailto:"):
                self.mailto.append(urllib.parse.unquote(href[7:].split("?")[0]))
            elif low.startswith("tel:"):
                self.tel.append(urllib.parse.unquote(href[4:]))
            elif href:
                self.links.append(href)
        if tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self._skip:
            self._skip -= 1
        if tag == "title":
            self._in_title = False
        if tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._skip:
            return
        if self._in_title:
            self.title += data
            return
        self.parts.append(data)

    def text(self):
        raw = "".join(self.parts)
        lines = [" ".join(line.split()) for line in raw.splitlines()]
        kept = []
        for line in lines:
            if line and (not kept or kept[-1] != line):
                kept.append(line)
        return "\n".join(kept)


def normalize_url(url):
    url = (url or "").strip()
    if not url:
        return ""
    if not re.match(r"https?://", url, re.IGNORECASE):
        url = "https://" + url
    parts = urllib.parse.urlsplit(url)
    if not parts.netloc:
        return ""
    return urllib.parse.urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path or "/", "", ""))


def host_of(url):
    host = urllib.parse.urlsplit(normalize_url(url)).netloc.lower()
    return host.removeprefix("www.")


def _fetch(url, want_html=True):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5" if want_html else "text/plain,*/*",
            "Accept-Language": "en,ar;q=0.8",
        },
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        kind = response.headers.get("Content-Type", "")
        if want_html and "html" not in kind.lower():
            raise SiteError("failed", "the page is not a web page")
        body = response.read(MAX_BYTES)
        charset = response.headers.get_content_charset() or "utf-8"
        return response.geturl(), body.decode(charset, errors="replace")


def _robots(root):
    parser = urllib.robotparser.RobotFileParser()
    try:
        _, text = _fetch(urllib.parse.urljoin(root, "/robots.txt"), want_html=False)
    except Exception:
        parser.parse([])
        return parser
    parser.parse(text.splitlines())
    return parser


def _parse(html):
    page = _Page()
    try:
        page.feed(html)
        page.close()
    except Exception:
        pass
    return page


def _candidates(base_url, links, host):
    ranked = {}
    for href in links:
        absolute = urllib.parse.urljoin(base_url, href)
        parts = urllib.parse.urlsplit(absolute)
        if parts.scheme not in {"http", "https"}:
            continue
        if parts.netloc.lower().removeprefix("www.") != host:
            continue
        path = parts.path.lower().rstrip("/")
        if not path or path.endswith(SKIP_EXT):
            continue
        clean = urllib.parse.urlunsplit((parts.scheme, parts.netloc.lower(), parts.path, "", ""))
        for rank, word in enumerate(KEYWORDS):
            if word in path:
                depth = path.count("/")
                score = (rank, depth, len(path))
                if clean not in ranked or score < ranked[clean]:
                    ranked[clean] = score
                break
    return [url for url, _ in sorted(ranked.items(), key=lambda pair: pair[1])]


def _emails(page_list):
    found = []
    for page in page_list:
        for value in page["mailto"] + EMAIL_RE.findall(page["text"]):
            email = value.strip().strip(".,;:").lower()
            if not EMAIL_RE.fullmatch(email):
                continue
            if any(bit in email for bit in NOISE_EMAIL) or email.endswith(SKIP_EXT):
                continue
            if email not in found:
                found.append(email)
    return found[:6]


def _phones(page_list):
    found = []
    seen = set()
    for page in page_list:
        for value in page["tel"] + PHONE_RE.findall(page["text"]):
            phone = " ".join(value.split()).strip(" .-")
            digits = re.sub(r"\D", "", phone)
            if not 8 <= len(digits) <= 15 or digits in seen:
                continue
            seen.add(digits)
            found.append(phone)
    return found[:6]


def read_site(url):
    """Read a company's homepage and a few of its about, product, and contact pages."""
    start = normalize_url(url)
    if not start:
        raise SiteError("failed", "no website address")
    host = host_of(start)
    root = f"{urllib.parse.urlsplit(start).scheme}://{urllib.parse.urlsplit(start).netloc}/"
    robots = _robots(root)
    if not robots.can_fetch(AGENT, start):
        raise SiteError("blocked", "the site asks automated readers not to visit")

    try:
        final_url, html = _fetch(start)
    except SiteError:
        raise
    except urllib.error.HTTPError as err:
        raise SiteError("failed", f"the site answered {err.code}") from err
    except Exception as err:
        reason = getattr(err, "reason", None) or err
        raise SiteError("failed", f"could not open it ({str(reason)[:120]})") from err

    host = host_of(final_url) or host
    home = _parse(html)
    pages = [{
        "url": final_url,
        "title": " ".join(home.title.split()),
        "description": home.description,
        "text": home.text(),
        "mailto": home.mailto,
        "tel": home.tel,
    }]

    for link in _candidates(final_url, home.links, host):
        if len(pages) >= MAX_PAGES:
            break
        if not robots.can_fetch(AGENT, link) or any(p["url"] == link for p in pages):
            continue
        try:
            got_url, body = _fetch(link)
        except Exception:
            continue
        if any(p["url"].rstrip("/") == got_url.rstrip("/") for p in pages):
            continue
        page = _parse(body)
        pages.append({
            "url": got_url,
            "title": " ".join(page.title.split()),
            "description": page.description,
            "text": page.text(),
            "mailto": page.mailto,
            "tel": page.tel,
        })

    emails = _emails(pages)
    phones = _phones(pages)
    budget = TOTAL_CHARS
    trimmed = []
    for page in pages:
        text = page["text"][: min(PAGE_CHARS, max(budget, 0))]
        budget -= len(text)
        trimmed.append({
            "url": page["url"],
            "title": page["title"],
            "description": page["description"],
            "text": text,
        })
    return {"url": final_url, "host": host, "pages": trimmed, "emails": emails, "phones": phones}


def run_tests():
    page = _parse(
        """<html><head><title> Acme Bank </title><meta name="description" content="Banking for Lebanon"></head>
        <body><nav><a href="/about-us">About</a><a href="/products/loans">Loans</a><a href="https://other.com/about">x</a>
        <a href="/brochure.pdf">pdf</a><a href="mailto:info@acmebank.com.lb">mail</a><a href="tel:+961 1 234 567">call</a></nav>
        <script>var a = "hidden@x.com";</script><p>Call us on +961 1 234 567 or write to sales@acmebank.com.lb.</p></body></html>"""
    )
    assert page.title.strip() == "Acme Bank", page.title
    assert page.description == "Banking for Lebanon"
    assert "hidden@x.com" not in page.text()
    links = _candidates("https://www.acmebank.com.lb/", page.links, "acmebank.com.lb")
    assert links == ["https://www.acmebank.com.lb/about-us", "https://www.acmebank.com.lb/products/loans"], links
    pages = [{"text": page.text(), "mailto": page.mailto, "tel": page.tel}]
    assert _emails(pages) == ["info@acmebank.com.lb", "sales@acmebank.com.lb"], _emails(pages)
    assert _phones(pages) == ["+961 1 234 567"], _phones(pages)
    assert host_of("https://www.Phaxis.com/") == "phaxis.com"
    assert normalize_url("phaxis.com") == "https://phaxis.com/"
    print("website: ok")


if __name__ == "__main__":
    run_tests()

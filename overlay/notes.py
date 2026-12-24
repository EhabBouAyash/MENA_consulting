import json
import re
from datetime import datetime
from pathlib import Path

MAX_ITEMS = 200
GENERIC_COMPANIES = {
    "linkedin",
    "linked in",
    "unknown",
    "unknown company",
    "n/a",
    "na",
    "none",
    "null",
    "company",
}


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def clip(value, limit):
    text = " ".join(str(value or "").split())
    return text[:limit].rstrip()


def as_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "yes", "1"}
    return False


def as_list(value):
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return value
    return []


def slug(name):
    text = clip(name, 120).casefold()
    text = text.replace("&", " and ")
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    text = re.sub(r"[\s_]+", "-", text).strip("-")
    text = re.sub(r"-{2,}", "-", text)
    if text.startswith("the-"):
        text = text[4:]
    return text[:80]


def clean_company(name):
    text = clip(name, 120)
    if text.casefold() in GENERIC_COMPANIES:
        return ""
    return text


def mentions_company(company, text):
    """True when the company name, or its main word, appears in the text."""
    blob = re.sub(r"[^a-z0-9]+", " ", str(text or "").casefold())
    name = re.sub(r"[^a-z0-9]+", " ", clean_company(company).casefold()).strip()
    if not name or not blob:
        return False
    if name in blob:
        return True
    core = re.sub(r"\b(llc|inc|ltd|limited|corp|corporation|plc|sal|co|company)\b", " ", name)
    core = re.sub(r"\s+", " ", core).strip()
    if len(core) >= 4 and core in blob:
        return True
    words = [word for word in core.split() if len(word) >= 5]
    return bool(words) and words[0] in blob.split()


def same_org(left, right):
    a, b = slug(left), slug(right)
    if not a or not b:
        return False
    if a == b:
        return True
    short, long = (a, b) if len(a) <= len(b) else (b, a)
    if len(short) < 4:
        return False
    return long.startswith(short + "-")


def empty_state():
    return {"current": None, "order": [], "items": {}}


def blank_item(item_id, company):
    return {
        "id": item_id,
        "company": company,
        "page_type": "",
        "role": "",
        "what_they_do": "",
        "about": "",
        "main_product": "",
        "location": "",
        "employees": "",
        "email": "",
        "phone": "",
        "leverage": "",
        "website": "",
        "site_host": "",
        "site_status": "",
        "site_pages": 0,
        "site_error": "",
        "saved_sig": "",
        "saved_at": "",
        "fit": "unclear",
        "fit_reason": "",
        "signals": [],
        "people": [],
        "facts": [],
        "outreach": "",
        "look_next": "",
        "reads": 0,
        "updated": now_iso(),
    }


def norm_fit(value):
    value = str(value or "").strip().lower()
    return value if value in {"high", "medium", "low", "unclear"} else "unclear"


def clean_website(value):
    text = clip(value, 200).strip("<>()[].,;")
    if not text or "linkedin.com" in text.casefold():
        return ""
    if text.casefold().startswith("www."):
        text = "https://" + text
    if not re.match(r"https?://", text, re.IGNORECASE):
        if not re.match(r"^[A-Za-z0-9.-]+\.[A-Za-z]{2,}(/.*)?$", text):
            return ""
        text = "https://" + text
    return text


def _site_host(url):
    host = re.sub(r"^https?://", "", url, flags=re.IGNORECASE).split("/")[0]
    return host.removeprefix("www.").casefold()


EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def clean_email(value):
    text = clip(value, 120).strip("<>()[].,;:").removeprefix("mailto:").lower()
    if not EMAIL_RE.match(text) or text.endswith((".png", ".jpg", ".svg", ".gif", ".webp")):
        return ""
    return text


def clean_phone(value):
    text = clip(value, 40).removeprefix("tel:")
    if re.search(r"[^\d+\s().-]", text):
        return ""
    digits = re.sub(r"\D", "", text)
    if not 7 <= len(digits) <= 15:
        return ""
    return text.strip(" .-")


SITE_DONE = {"read", "failed", "blocked"}


def needs_site_read(item):
    website = (item or {}).get("website") or ""
    if not website or item.get("site_status") == "reading":
        return False
    return _site_host(website) != (item.get("site_host") or "")


def missing_for_save(item):
    if not item:
        return ["a company"]
    missing = []
    if clean_company(item.get("company")) in {"", "Unknown company"}:
        missing.append("the company name")
    if not item.get("about"):
        missing.append("the about section")
    if not item.get("main_product"):
        missing.append("the main product")
    if item.get("website") and (item.get("site_status") not in SITE_DONE or needs_site_read(item)):
        missing.append("the website")
    return missing


def ready_to_save(item):
    return not missing_for_save(item) and item.get("fit") != "low"


def save_signature(item):
    """Changes only when facts that belong in the CSV change, not when the model rephrases."""
    keys = ("company", "email", "phone", "website", "location", "employees", "site_status")
    values = [(item or {}).get(key) or "" for key in keys]
    values += [bool(item.get("about")), bool(item.get("main_product"))]
    return json.dumps(values, ensure_ascii=False)


def apply_final(item, final):
    for key, limit in (("about", 1500), ("main_product", 400), ("leverage", 800)):
        text = clip(final.get(key), limit)
        if text:
            item[key] = text
    measure = norm_fit(final.get("fit_measure"))
    if measure != "unclear":
        item["fit"] = measure
        reason = clip(final.get("fit_reason"), 320)
        if reason:
            item["fit_reason"] = reason
    message = str(final.get("outreach_message") or "").strip()
    if item.get("fit") == "low":
        item["outreach"] = ""
    elif message:
        item["outreach"] = message[:2500]
    item["saved_sig"] = save_signature(item)
    item["saved_at"] = now_iso()
    return item


def csv_row(item):
    return {
        "company_name": item.get("company", ""),
        # Without enough evidence for an overlap, the company is not a fit yet.
        "fit_measure": item.get("fit") if item.get("fit") in {"high", "medium", "low"} else "low",
        "email": item.get("email", ""),
        "phone_number": item.get("phone", ""),
        "about": item.get("about", ""),
        "website": item.get("website", ""),
        "location": item.get("location", ""),
        "number_of_employees": item.get("employees", ""),
        "main_product": item.get("main_product", ""),
        "leverage": item.get("leverage", ""),
        "outreach_message": item.get("outreach", ""),
    }


def norm_page(value):
    value = str(value or "").strip().lower()
    return value if value in {"job", "company", "person", "other"} else ""


def merge_texts(old, new, limit, item_limit):
    merged = []
    seen = set()
    for value in list(old or []) + list(as_list(new)):
        if not isinstance(value, str):
            continue
        text = clip(value, item_limit)
        key = text.casefold()
        if not text or key in seen:
            continue
        seen.add(key)
        merged.append(text)
    if len(merged) > limit:
        merged = merged[-limit:]
    return merged


def merge_people(old, new):
    ordered = []
    index = {}
    for source in (old or []), as_list(new):
        for person in source:
            if isinstance(person, str):
                person = {"name": person, "title": "", "why": ""}
            if not isinstance(person, dict):
                continue
            name = clip(person.get("name"), 80)
            if not name or name.casefold() in GENERIC_COMPANIES:
                continue
            key = name.casefold()
            title = clip(person.get("title"), 120)
            why = clip(person.get("why"), 220)
            if key in index:
                current = ordered[index[key]]
                if title:
                    current["title"] = title
                if why:
                    current["why"] = why
                continue
            index[key] = len(ordered)
            ordered.append({"name": name, "title": title, "why": why})
    return ordered[:8]


def _reorder(state, key):
    state["order"] = [key] + [i for i in state["order"] if i != key and i in state["items"]]
    for item_id in list(state["items"]):
        if item_id not in state["order"]:
            state["order"].append(item_id)
    state["current"] = key
    if len(state["order"]) > MAX_ITEMS:
        for extra in state["order"][MAX_ITEMS:]:
            state["items"].pop(extra, None)
        state["order"] = state["order"][:MAX_ITEMS]


def _touch(item, update, light, source="screen"):
    if source == "screen":
        item["reads"] = int(item.get("reads") or 0) + 1
    item["updated"] = now_iso()
    look = clip(update.get("look_next"), 300)
    if look:
        item["look_next"] = look
    if light:
        return item

    page = norm_page(update.get("page_type"))
    if page:
        item["page_type"] = page
    role = clip(update.get("role"), 140)
    if role:
        item["role"] = role
    about = clip(update.get("what_they_do"), 500)
    if about:
        item["what_they_do"] = about
    site = clean_website(update.get("website"))
    old_site = item.get("website") or ""
    if site and source == "screen" and (not old_site or _site_host(site) != _site_host(old_site) or len(site) >= len(old_site)):
        item["website"] = site

    # The company's own site describes it better than a LinkedIn summary does.
    for key, limit in (("about", 1500), ("main_product", 400)):
        text = clip(update.get(key), limit)
        old = item.get(key) or ""
        if text and (not old or source == "site" or len(text) > len(old)):
            item[key] = text
    for key in ("location", "employees"):
        text = clip(update.get(key), 120)
        if text and not item.get(key):
            item[key] = text
    email = clean_email(update.get("email"))
    if email and not item.get("email"):
        item["email"] = email
    phone = clean_phone(update.get("phone"))
    if phone and not item.get("phone"):
        item["phone"] = phone
    leverage = clip(update.get("leverage"), 800)
    if leverage:
        item["leverage"] = leverage

    fit = norm_fit(update.get("fit"))
    if fit != "unclear" or item.get("fit") in {"", "unclear"}:
        item["fit"] = fit
    reason = clip(update.get("fit_reason"), 320)
    if reason and (fit != "unclear" or not item.get("fit_reason")):
        item["fit_reason"] = reason

    item["signals"] = merge_texts(item.get("signals"), update.get("signals"), 8, 180)
    item["people"] = merge_people(item.get("people"), update.get("people"))
    item["facts"] = merge_texts(item.get("facts"), update.get("facts"), 12, 240)

    outreach = clip(update.get("outreach"), 2000)
    if item["fit"] == "low":
        item["outreach"] = ""
    elif outreach:
        item["outreach"] = outreach
    return item


def resolve_target(state, update):
    company = clean_company(update.get("company"))
    current_id = state.get("current")
    current = state["items"].get(current_id) if current_id else None

    if not company:
        if current:
            return current_id, current["company"], False
        return "unknown-company", "Unknown company", False

    new_id = slug(company) or "unknown-company"
    if current and (current_id == "unknown-company" or same_org(current["company"], company)):
        display = company if current_id == "unknown-company" or len(company) >= len(current["company"]) else current["company"]
        renaming = current_id != new_id and current_id == "unknown-company"
        if same_org(current["company"], company) and current_id != "unknown-company":
            return current_id, display, False
        return new_id, display, renaming

    return new_id, company, False


def apply_update(state, update):
    update = update or {}
    if not isinstance(update, dict):
        raise ValueError("Update must be an object")

    current_id = state.get("current")
    current = state["items"].get(current_id) if current_id else None
    named = clean_company(update.get("company"))
    # nothing_new only means the same company. A different name is a new company.
    if (
        as_bool(update.get("nothing_new"))
        and current
        and current.get("company") != "Unknown company"
        and (not named or same_org(current["company"], named))
    ):
        return _touch(current, update, light=True)

    new_id, display, renaming = resolve_target(state, update)
    old_id = state.get("current")

    if renaming and old_id in state["items"] and old_id != new_id:
        unknown = state["items"].pop(old_id)
        state["order"] = [i for i in state["order"] if i != old_id]
        if new_id in state["items"]:
            item = state["items"][new_id]
            item["people"] = merge_people(item.get("people"), unknown.get("people"))
            item["facts"] = merge_texts(item.get("facts"), unknown.get("facts"), 12, 240)
            item["signals"] = merge_texts(item.get("signals"), unknown.get("signals"), 8, 180)
        else:
            unknown["id"] = new_id
            unknown["company"] = display
            state["items"][new_id] = unknown
            item = unknown
    elif new_id not in state["items"]:
        item = blank_item(new_id, display)
        state["items"][new_id] = item
    else:
        item = state["items"][new_id]

    if display and (item["company"] in {"", "Unknown company"} or len(display) >= len(item["company"])):
        item["company"] = display

    _touch(item, update, light=False)
    _reorder(state, new_id)
    return item


def merge_into(state, item_id, update, source="site"):
    item = state["items"].get(item_id)
    if not item or not isinstance(update, dict):
        return item
    return _touch(item, update, light=False, source=source)


def remove_person(state, item_id, name):
    item = state["items"].get(item_id)
    if not item:
        return None
    target = clip(name, 80).casefold()
    item["people"] = [p for p in item["people"] if p["name"].casefold() != target]
    item["updated"] = now_iso()
    return item


def delete_item(state, item_id):
    state["items"].pop(item_id, None)
    state["order"] = [i for i in state["order"] if i != item_id and i in state["items"]]
    if state.get("current") == item_id:
        state["current"] = state["order"][0] if state["order"] else None
    return state.get("current")


def drop_current(state, item_id):
    """Remove one company and leave the desk with no current company."""
    state["items"].pop(item_id, None)
    state["order"] = [i for i in state["order"] if i != item_id and i in state["items"]]
    state["current"] = None


def briefing_text(item):
    if not item:
        return ""
    lines = [item.get("company") or "Unknown company"]
    if item.get("role"):
        lines.append(item["role"])
    fit = item.get("fit") or "unclear"
    lines.append(f"Fit: {fit}")
    if item.get("fit_reason"):
        lines.append(item["fit_reason"])
    if item.get("what_they_do"):
        lines += ["", item["what_they_do"]]
    for label, key in (
        ("About", "about"),
        ("Main product", "main_product"),
        ("Website", "website"),
        ("Location", "location"),
        ("Employees", "employees"),
        ("Email", "email"),
        ("Phone", "phone"),
        ("What you can offer", "leverage"),
    ):
        if item.get(key):
            lines += ["", f"{label}: {item[key]}"]
    if item.get("signals"):
        lines += ["", "Signals:"]
        lines += [f"- {signal}" for signal in item["signals"]]
    if item.get("people"):
        lines += ["", "People on the page:"]
        for person in item["people"]:
            bit = person["name"]
            if person.get("title"):
                bit += f", {person['title']}"
            if person.get("why"):
                bit += f" — {person['why']}"
            lines.append(f"- {bit}")
    if item.get("facts"):
        lines += ["", "Notes:"]
        lines += [f"- {fact}" for fact in item["facts"]]
    if item.get("outreach"):
        lines += ["", "Note you could send:", item["outreach"]]
    if item.get("look_next"):
        lines += ["", f"Next: {item['look_next']}"]
    return "\n".join(lines).strip() + "\n"


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.state = empty_state()
        self.load()

    def load(self):
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict) or not isinstance(data.get("items"), dict):
            return
        items = {}
        for key, item in data["items"].items():
            if isinstance(item, dict) and item.get("company"):
                item.setdefault("id", key)
                for field, default in blank_item(item["id"], item["company"]).items():
                    if item.get(field) is None:
                        item[field] = default
                items[item["id"]] = item
        order = [i for i in data.get("order") or [] if i in items]
        for key in items:
            if key not in order:
                order.append(key)
        current = data.get("current")
        if current not in items:
            current = order[0] if order else None
        self.state = {"current": current, "order": order, "items": items}

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_name(self.path.name + ".tmp")
        temp.write_text(
            json.dumps(self.state, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        temp.replace(self.path)

    def apply(self, update):
        item = apply_update(self.state, update)
        self.save()
        return item

    def merge_into(self, item_id, update, source="site"):
        item = merge_into(self.state, item_id, update, source)
        if item:
            self.save()
        return item

    def current_item(self):
        return self.state["items"].get(self.state.get("current"))

    def remove_person(self, item_id, name):
        item = remove_person(self.state, item_id, name)
        if item:
            self.save()
        return item

    def delete(self, item_id):
        current = delete_item(self.state, item_id)
        self.save()
        return current


def _check(condition, message):
    if not condition:
        raise AssertionError(message)


def run_tests():
    state = empty_state()
    first = apply_update(state, {
        "company": "LinkedIn",
        "page_type": "job",
        "what_they_do": "A bank hiring someone to review loan files.",
        "fit": "high",
        "fit_reason": "The job is document review.",
        "signals": ["loan files"],
        "people": [{"name": "", "title": "HR"}],
        "facts": ["Hiring a credit admin"],
        "outreach": "Hello",
        "look_next": "Open the company page.",
    })
    _check(first["id"] == "unknown-company", "generic company name should not become the record")
    _check(first["people"] == [], "blank names are dropped")
    _check(first["outreach"] == "Hello", first["outreach"])

    named = apply_update(state, {
        "company": "Acme Bank",
        "same_company": True,
        "page_type": "company",
        "what_they_do": "A Lebanese bank.",
        "fit": "high",
        "signals": ["Arabic forms"],
        "people": [{"name": "Nada Saleh", "title": "Head of Operations", "why": "Owns the back office"}],
        "facts": ["Branches across Lebanon"],
        "outreach": "I noticed the credit admin role.",
        "look_next": "Open People.",
    })
    _check(named["id"] == "acme-bank", named["id"])
    _check("unknown-company" not in state["items"], "unknown record should be renamed")
    _check(len(named["facts"]) == 2, named["facts"])
    _check(named["people"][0]["name"] == "Nada Saleh", named["people"])

    longer = apply_update(state, {
        "company": "Acme Bank SAL",
        "page_type": "person",
        "people": [
            {"name": "Nada Saleh", "title": "COO", "why": "Named on the company page"},
            "Rami Haddad",
        ],
        "facts": ["Branches across Lebanon", "Uses paper onboarding"],
        "fit": "high",
        "outreach": "Updated note",
    })
    _check(longer["id"] == "acme-bank", "Acme Bank SAL should stay on the same record")
    _check(longer["company"] == "Acme Bank SAL", longer["company"])
    _check(len(longer["people"]) == 2, longer["people"])
    _check(longer["people"][0]["title"] == "COO", longer["people"])

    linkedin_only = apply_update(state, {"company": "Acme Bank", "website": "https://www.linkedin.com/company/acme"})
    _check(linkedin_only.get("website", "") == "", "a LinkedIn URL is not the company website")
    with_site = apply_update(state, {"company": "Acme Bank", "website": "www.acmebank.com.lb"})
    _check(with_site["website"] == "https://www.acmebank.com.lb", with_site["website"])

    other = apply_update(state, {
        "company": "Northwind Legal",
        "page_type": "company",
        "fit": "low",
        "fit_reason": "A software studio with no document work in view.",
        "what_they_do": "Builds mobile games.",
        "outreach": "This should be cleared",
        "facts": ["Games studio"],
    })
    _check(other["id"] == "northwind-legal", other["id"])
    _check(other["outreach"] == "", "a low fit clears the draft")
    _check("acme-bank" in state["items"], "the bank record should remain")
    _check(state["current"] == "northwind-legal", state["current"])

    paused = apply_update(state, {"nothing_new": "true", "look_next": "Scroll the About section."})
    _check(paused["facts"] == ["Games studio"], paused["facts"])
    _check(paused["look_next"] == "Scroll the About section.", paused["look_next"])
    _check(paused["reads"] == 2, paused["reads"])

    switched = apply_update(state, {"nothing_new": True, "company": "Cedar Logistics", "fit": "medium"})
    _check(switched["company"] == "Cedar Logistics", switched["company"])
    _check(state["current"] == "cedar-logistics", state["current"])
    _check(mentions_company("ClearCaptions, LLC", "ClearCaptions phone for hearing loss"), "name on screen")
    _check(not mentions_company("ClearCaptions, LLC", "Bioscope AI longevity platform"), "other company")

    _check(not same_org("Al", "Al Ahli"), "short names must not glue unrelated companies together")
    _check(same_org("Acme", "Acme Inc"), "Acme and Acme Inc are the same organisation")

    text = briefing_text(state["items"]["acme-bank"])
    _check("Nada Saleh" in text and "Note you could send" in text, text)

    bank = state["items"]["acme-bank"]
    _check(missing_for_save(bank) == ["the about section", "the main product", "the website"], missing_for_save(bank))
    apply_update(state, {
        "company": "Acme Bank",
        "about": "A Lebanese retail bank.",
        "main_product": "Retail loans",
        "location": "Beirut, Lebanon",
        "employees": "501-1,000 employees",
        "email": "not an email",
        "phone": "call us",
        "leverage": "Arabic loan file extraction.",
    })
    _check(bank["email"] == "" and bank["phone"] == "", (bank["email"], bank["phone"]))
    _check(needs_site_read(bank), "a website that was never read needs reading")
    _check(not ready_to_save(bank), "the website must be read first")
    bank["site_host"] = "acmebank.com.lb"
    bank["site_status"] = "read"
    reads_before = bank["reads"]
    merge_into(state, "acme-bank", {
        "about": "Acme Bank is a Lebanese retail bank serving families and small businesses since 1962.",
        "main_product": "Retail and SME loans, with branch-based onboarding",
        "location": "Somewhere else",
        "email": "INFO@acmebank.com.lb",
        "phone": "+961 1 234 567",
        "website": "https://phishing.example",
    })
    _check(bank["about"].startswith("Acme Bank is a Lebanese"), bank["about"])
    _check(bank["location"] == "Beirut, Lebanon", "the first location stays")
    _check(bank["email"] == "info@acmebank.com.lb" and bank["phone"] == "+961 1 234 567", bank)
    _check(bank["website"] == "https://www.acmebank.com.lb", "a site read cannot change the website")
    _check(bank["reads"] == reads_before, "a site read is not a screen read")
    _check(ready_to_save(bank), missing_for_save(bank))
    sig = save_signature(bank)
    apply_final(bank, {"about": "Final about.", "leverage": "Offer.", "outreach_message": "Hi,\n\nEhab"})
    _check(bank["saved_sig"] == sig and bank["outreach"] == "Hi,\n\nEhab", bank)
    bank["about"] = "Reworded about."
    _check(save_signature(bank) == sig, "rewording does not trigger another save")
    row = csv_row(bank)
    _check(row["company_name"] == "Acme Bank SAL" and row["number_of_employees"] == "501-1,000 employees", row)
    _check(row["fit_measure"] == "high" and "contacted" not in row, row)
    apply_final(bank, {"fit_measure": "low", "fit_reason": "Core work is AWS upkeep.", "outreach_message": "Hi"})
    _check(bank["fit"] == "low" and bank["outreach"] == "", "a low final fit clears the message")
    _check(csv_row(bank)["fit_measure"] == "low", csv_row(bank))

    removed = remove_person(state, "acme-bank", "Rami Haddad")
    _check(len(removed["people"]) == 1, removed["people"])
    delete_item(state, "northwind-legal")
    _check("northwind-legal" not in state["items"], "delete should drop the record")
    _check(state["current"] == "acme-bank", state["current"])
    drop_current(state, "acme-bank")
    _check("acme-bank" not in state["items"] and state["current"] is None, state)
    _check("cedar-logistics" in state["items"], "emptying the queue keeps earlier companies")

    store_path = Path(__file__).resolve().parent / "data" / "_test.json"
    store_path.parent.mkdir(parents=True, exist_ok=True)
    if store_path.exists():
        store_path.unlink()
    store = Store(store_path)
    store.apply({"company": "Cedar Insurance", "fit": "medium", "facts": ["Claims files"]})
    again = Store(store_path)
    _check(again.current_item()["company"] == "Cedar Insurance", again.state)
    store_path.unlink(missing_ok=True)
    print("notes: ok")


if __name__ == "__main__":
    run_tests()

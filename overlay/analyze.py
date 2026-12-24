import json
import re
import urllib.error
import urllib.request

from errors import DeskError

ABOUT_EHAB = """The user is Ehab Ayash, an AI engineer in Lebanon who runs a small AI consulting and automation practice for companies in the Middle East and North Africa. He starts with a small paid pilot on a client's real files, and says so when AI is a poor fit.

His demonstrated experience, which is the only thing fit is measured against:
- Document processing: pipelines that read PDFs and scans, including Arabic OCR, and extract, validate, and normalize names, dates, amounts, and reference numbers into spreadsheets, CSV files, or internal systems. He has run this on thousands of documents in production.
- Language model tasks: entity extraction, summarization, classification, sentiment and intent detection, and prompt design for consistent output.
- Search and question answering over a company's own documents (RAG): hybrid keyword and meaning-based search, reranking, and bilingual Arabic and English retrieval, including Arabic legal documents.
- AI agents: multi-step agent workflows in LangGraph, with memory and retrieval.
- Models: choosing, evaluating, and running open-source language models on the client's own servers (vLLM, Ollama), or using hosted model APIs such as Claude or OpenAI.
- Backend and data work: Python services and REST APIs on Linux servers (Flask, Gunicorn, Nginx, Redis, systemd), ETL scripts, web scrapers, data cleaning, and data migration into SQL databases.
- He writes most of his code with AI coding tools, so an unfamiliar programming language, library, or framework is not a limit on its own.

He is not proficient in building, running, or maintaining systems on cloud platforms such as AWS, Azure, or Google Cloud, or in administering enterprise platforms such as Salesforce, SAP, or ServiceNow. Calling a hosted model API as one small part of a system is fine; owning or maintaining infrastructure on those platforms is not his work."""

RULES = """Never invent a person, title, email, phone number, headcount, address, or statistic. Never guess an email from a name.

main_product is exactly what the company sells or builds, as specifically as the source allows: name the product or service, what it does, and who it is for. "A cloud payroll app for restaurant chains" is right. "Software" or "solutions" is wrong. Leave it empty if the source does not say.

about is two to four sentences: what the company does and its mission, in plain words, taken from what the source says.

leverage is one to three sentences: the specific thing Ehab could offer this company that would get their attention, tied to something real in the source. Name the workflow and the result. If there is no honest angle, say so plainly.

fit measures how strongly Ehab's demonstrated experience overlaps with the work this company needs. Compare only two things: his experience as listed above, and what the source says about the job description and the services or products the company provides. Nothing else is evidence. Industry, size, country, reputation, or the idea that the company "could use AI" does not count. Never raise fit on a hunch, a guess about hidden needs, or a vague link such as "they probably handle documents" or "they are a tech company".
- high: the source names concrete tasks that his experience covers directly, and that kind of task is most of the core work. Also high when the named work is simple, well defined, and easy for him to deliver and keep running, such as a small Python automation, a scraper, a data-cleaning or spreadsheet job, or a basic question-answering bot over documents, even if it is outside his specialty.
- medium: a real, named overlap, but it covers only part of the work, or the rest needs skills outside his experience.
- low: little or no named overlap, an overlap that is only a vague link, or core work that is building, running, or maintaining systems on AWS, Azure, Google Cloud, or another platform he is not proficient in.
- unclear: the source does not show a job description or what the company provides.
Work that requires maintaining systems built on AWS, Azure, Google Cloud, or a similar platform he is not proficient in is never high: at most medium when that platform work is a small part, and low when it is central. A language, library, or framework he has not used does not lower fit, since he builds with AI coding tools. When torn between two levels, choose the lower one.

fit_reason is one or two sentences. Name the specific task from the source and the part of his experience that matches it. For medium or low, say what is missing or which platform holds it back."""

OUTREACH = """outreach_message is the first message Ehab sends. Write it only from the notes. Do not ask for missing inputs; leave out anything the notes do not contain.

You write outreach messages for Ehab Bou Ayash, who runs Bayes Row, an AI consulting and automation company based in Lebanon.

Use these inputs when the notes have them: the recipient's name, role, and company; what was actually looked at (a LinkedIn profile, a job post, or the company website) and the relevant details; and the problem or workflow they seem to have.

Structure:
1. "Hi [Name]," only when the notes show the person this message is for, such as a profile that was opened. A list of leaders on a website is not enough, and a first name shared by two people is not enough. Otherwise write "Hi,". Never invent a name.
2. A human introduction: "My name is Ehab Bou Ayash. I run a consulting company called Bayes Row," then say what was actually looked at, such as "and I took a look at your job post on LinkedIn" or "and I took a look at your website." Then one specific observation about them or their company. Mention only things that were actually looked at.
3. Their problem, in plain everyday language. If it is inferred, say "I imagine" or "It sounds like".
4. How Bayes Row would solve it: one concrete workflow, what gets easier for their team, and that uncertain cases go to a person.
5. A low-risk next step: a small paid pilot on real examples, showing what works and what doesn't.
6. One easy question inviting a short call.
7. Sign-off, exactly:
Best,
Ehab Bou Ayash
Bayes Row
bayesrow.com
LinkedIn: https://www.linkedin.com/in/ehab-bou-ayash/

Style:
- Focus on their problem, not Ehab's résumé. No list of skills or past projects. At most one short, natural line of experience, only if it directly supports the solution.
- Sound like one person writing to another. Short sentences, contractions, no buzzwords, nothing that reads rehearsed.
- 100 to 150 words before the sign-off.
- Vary the wording between recipients while keeping the structure.
- Never invent facts, clients, results, numbers, or familiarity with the recipient. Do not put an email address or phone number in the message."""

PAGE_BODY = f"""{ABOUT_EHAB}

Return one JSON object. Use only text in the SOURCE and facts already in the notes. If no person is visible, return an empty people list. In look_next you may name a role to go find, such as operations or compliance, but that role is not a person.

company is the organisation, never a person's name and never LinkedIn. On a profile, use the employer if it is visible, otherwise leave company empty. role is the job title on a job post, otherwise empty. A LinkedIn job-search page still counts as a job post when one listing is selected: the company and title in the details pane, or the highlighted result, are the company and role. Do not leave company empty just because other job results are also visible. Leave company empty only when no single employer is selected. website is the company's own site only when a URL is visible on screen. Leave it empty if you only see LinkedIn. Never invent a domain.

location is the company's headquarters as shown, such as "New York, NY". employees is the company size as written, such as "51-200 employees". email and phone only when written on screen.

{RULES}

outreach is a draft of the first message. Follow the outreach rules below, and leave it empty when fit is low.

{OUTREACH}

look_next is one sentence telling him what to click or scroll next. If the LinkedIn page does not show how the company actually works, and a company website is visible, tell him to open the About tab where the website is listed. If the SOURCE is not a company, job, or person, and no single job is selected, say what is on screen and set fit to unclear.

The notes are from the company looked at before this read. If the SOURCE is a different organisation, ignore those notes: set same_company to false, nothing_new to false, and describe the organisation on screen. nothing_new may be true only when the SOURCE is still that same organisation and adds nothing material. same_company is true only when the SOURCE is still that organisation.
"""

SCREEN_SYSTEM = (
    "You read one screenshot of a computer screen. The user is researching a possible client and is browsing "
    "the page himself, usually on LinkedIn. You only see this one picture. You do not browse, click, or message anyone.\n\n"
    + PAGE_BODY.replace("SOURCE", "picture")
)

TEXT_SYSTEM = (
    "You read text taken from a computer screen by text recognition. The user is researching a possible client "
    "and is browsing himself, usually on LinkedIn: a job post, its full description, and the company's About tab. "
    "The text was collected from several screens as he scrolled and clicked, in the order he saw it, with repeated "
    "lines removed. It includes stray words from menus, tabs, buttons, sidebars, and ads; ignore those. If it "
    "covers more than one organisation, describe the one most of the text is about. You do not browse, "
    "click, or message anyone.\n\n"
    + PAGE_BODY.replace("SOURCE", "screen text")
)

# The screen text sent in one request; about 10,000 tokens.
TEXT_LIMIT = 40000

SCREEN_KEYS = """Return JSON with these keys:
same_company (boolean),
nothing_new (boolean),
company (string),
page_type (job, company, person, or other),
role (string),
what_they_do (string),
about (string),
main_product (string),
website (string),
location (string),
employees (string),
email (string),
phone (string),
fit (high, medium, low, or unclear),
fit_reason (string),
signals (array of short strings),
people (array of objects with name, title, and why),
facts (array of short strings),
leverage (string),
outreach (string),
look_next (string).
"""

SITE_SYSTEM = f"""You read text taken from a company's own website: the homepage and a few of its about, product, and contact pages. The user is researching this company as a possible client.

{ABOUT_EHAB}

Return one JSON object. Use only the website text and the notes. The website is the best source for about and main_product, so be specific there.

email must be copied exactly from the list of emails found on the site, or left empty. phone must be copied exactly from the list of phone numbers found on the site, or left empty. Prefer a general business, sales, or partnerships address over a support or careers one. people lists only names written on the site, with their title, such as a leadership page. location is the headquarters if the site states it.

{RULES}

facts are short, concrete things the site says that matter for a pitch: industries served, clients named, offices, scale, technology they mention. signals are reasons this company might need Ehab's work. look_next is one sentence telling the user what to check next, if anything.
"""

SITE_KEYS = """Return JSON with these keys:
what_they_do (string),
about (string),
main_product (string),
location (string),
employees (string),
email (string),
phone (string),
fit (high, medium, low, or unclear),
fit_reason (string),
signals (array of short strings),
people (array of objects with name, title, and why),
facts (array of short strings),
leverage (string),
look_next (string).
"""

FINAL_SYSTEM = f"""You turn research notes about one company into a single row for a prospect list. Everything you need is in the notes. Use nothing else.

{ABOUT_EHAB}

{RULES}

{OUTREACH}

fit_measure is your final fit judgment from the notes, using the fit rules above, and must be exactly high, medium, or low. If the notes do not show the company's needs or services clearly enough to prove a strong overlap, it is not high. If fit_measure is low, leave outreach_message empty.

Return one JSON object with these keys: about (string), main_product (string), leverage (string), fit_measure (high, medium, or low), fit_reason (string), outreach_message (string).
"""


def parse_model_json(text):
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            raise DeskError("json", "The model sent an unreadable answer. Try again.")
        try:
            data = json.loads(raw[start : end + 1])
        except json.JSONDecodeError as err:
            raise DeskError("json", "The model sent an unreadable answer. Try again.") from err
    if not isinstance(data, dict):
        raise DeskError("json", "The model sent an unreadable answer. Try again.")
    return data


NOTE_KEYS = (
    "company",
    "page_type",
    "role",
    "what_they_do",
    "about",
    "main_product",
    "website",
    "location",
    "employees",
    "email",
    "phone",
    "fit",
    "fit_reason",
    "signals",
    "people",
    "facts",
    "leverage",
    "outreach",
    "look_next",
    "site_status",
)


def _notes_json(item):
    return json.dumps({key: (item or {}).get(key) for key in NOTE_KEYS}, ensure_ascii=False)


def _prior_text(prior):
    if not prior:
        return "No notes yet. This is the first read, or the screen is a different company from the last one."
    return "Notes so far:\n" + _notes_json(prior)


def _request(config, body):
    payload = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        f"{config.base_url}/chat/completions",
        data=payload,
        headers={
            "Authorization": f"Bearer {config.api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(detail)
            message = parsed.get("error", {}).get("message") or detail
        except json.JSONDecodeError:
            message = detail or err.reason
        return err.code, {"error": {"message": str(message)[:500]}}
    except urllib.error.URLError as err:
        raise DeskError("model", f"Could not reach the model provider. {err.reason}") from err
    except TimeoutError as err:
        raise DeskError("model", "The model took too long. Try again.") from err


def _message(payload):
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict):
        return str(error.get("message") or "")
    return ""


def _chat(config, messages, max_tokens, reasoning="none"):
    if not config.api_key:
        raise DeskError(
            "no_key",
            "Add an API key to overlay/.env, save the file, and relaunch. Each read sends what is on your screen to that provider.",
        )
    body = {
        "model": config.model,
        "messages": messages,
        "max_completion_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        "reasoning_effort": reasoning,
    }
    # gpt-6-luna only accepts temperature when reasoning is off.
    if reasoning == "none":
        body["temperature"] = 0.2

    for _ in range(5):
        status, payload = _request(config, body)
        if status < 300:
            break
        message = _message(payload) or f"The model request failed ({status})."
        lowered = message.lower()
        if status == 401:
            raise DeskError("auth", "The API key was rejected. Check overlay/.env and relaunch.")
        if status == 429:
            raise DeskError("rate", "The model provider is busy. Wait a moment, then try again.")
        if "response_format" in lowered and "response_format" in body:
            body.pop("response_format")
            continue
        if "reasoning" in lowered and "reasoning_effort" in body:
            body.pop("reasoning_effort")
            continue
        if "temperature" in lowered and "temperature" in body:
            body.pop("temperature")
            continue
        if "max_completion_tokens" in lowered and "max_completion_tokens" in body:
            body["max_tokens"] = body.pop("max_completion_tokens")
            continue
        raise DeskError("model", f"{config.model}: {message}")
    else:
        raise DeskError("model", f"{config.model} kept rejecting the request.")

    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as err:
        raise DeskError("json", "The model sent an unreadable answer. Try again.") from err
    if isinstance(content, list):
        content = "\n".join(part.get("text", "") for part in content if isinstance(part, dict))
    return parse_model_json(content)


def read_page(config, image_b64, prior):
    messages = [
        {"role": "system", "content": SCREEN_SYSTEM},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": _prior_text(prior) + "\n\n" + SCREEN_KEYS},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{image_b64}", "detail": config.detail},
                },
            ],
        },
    ]
    return _chat(config, messages, max_tokens=2500)


def read_text(config, text, prior):
    user = f"{_prior_text(prior)}\n\nScreen text:\n{text[:TEXT_LIMIT]}\n\n{SCREEN_KEYS}"
    return _chat(
        config,
        [{"role": "system", "content": TEXT_SYSTEM}, {"role": "user", "content": user}],
        max_tokens=2500,
    )


def read_site(config, item, site):
    pages = "\n\n".join(
        f"PAGE {page['url']}\nTitle: {page['title']}\nDescription: {page['description']}\n{page['text']}"
        for page in site["pages"]
    )
    user = (
        f"Notes so far:\n{_notes_json(item)}\n\n"
        f"Emails found on the site: {json.dumps(site['emails'])}\n"
        f"Phone numbers found on the site: {json.dumps(site['phones'], ensure_ascii=False)}\n\n"
        f"Website text:\n{pages}\n\n{SITE_KEYS}"
    )
    update = _chat(
        config,
        [{"role": "system", "content": SITE_SYSTEM}, {"role": "user", "content": user}],
        max_tokens=2500,
    )
    # The model may only pick contact details that were really on the site.
    emails = {email.lower() for email in site["emails"]}
    if str(update.get("email") or "").strip().lower() not in emails:
        update["email"] = ""
    phones = {re.sub(r"\D", "", phone) for phone in site["phones"]}
    if re.sub(r"\D", "", str(update.get("phone") or "")) not in phones:
        update["phone"] = ""
    for key in ("company", "website", "nothing_new", "same_company", "page_type", "role"):
        update.pop(key, None)
    return update


def finalize(config, item):
    user = f"Research notes:\n{_notes_json(item)}"
    return _chat(
        config,
        [{"role": "system", "content": FINAL_SYSTEM}, {"role": "user", "content": user}],
        max_tokens=4000,
        reasoning="low",
    )


def run_tests():
    sample = parse_model_json('```json\n{"company": "Acme", "fit": "high"}\n```')
    assert sample["company"] == "Acme"
    wrapped = parse_model_json('Here you go:\n{"company": "Beta"}\nThanks')
    assert wrapped["company"] == "Beta"
    try:
        parse_model_json("no json here")
    except DeskError as err:
        assert err.code == "json"
    else:
        raise AssertionError("expected a json error")
    print("analyze: ok")


if __name__ == "__main__":
    run_tests()

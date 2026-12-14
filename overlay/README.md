# Client desk

A panel that sits on top of your screen while you look for clients. You open the job, the company, and the people yourself. When you ask, it photographs the main display — the panel itself is left out, so the page underneath is included — and turns that picture into notes: what the company does, whether it fits the document work, who was actually on the page, and the next place to click.

When the company's own website shows up on screen, the panel reads that website too: the homepage and up to five of its about, product, team, and contact pages. It follows the site's robots.txt and skips sites that ask automated readers to stay out. Once a company has its name, about section, main product, and website read, the panel writes a final outreach message and saves the company to `companies.csv` in this folder.

It does not sign in to LinkedIn, call LinkedIn, click, scroll, or message anyone. The screenshot and website text are sent to the model named in `.env` and are not kept.

## Setup

From this folder:

```bash
./run
```

`./run` keeps the panel's libraries inside `.venv` in this folder. They are not installed into your system Python, so other projects are left alone.

The first launch creates `.env`. Put your key on the `OPENAI_API_KEY` line. The model is `gpt-6-luna` unless you set `OVERLAY_MODEL`. Any OpenAI-compatible endpoint works through `OPENAI_BASE_URL`. Relaunch after saving the key.

macOS will ask for two permissions:

- **Screen Recording** for the app that launched it (Terminal or Cursor). Without this, the picture comes back blank. Quit and run again after allowing it.
- **Accessibility**, if you want the keyboard shortcuts. The buttons work without it.

Shortcuts, while the panel is running:

- Cmd+Shift+C reads the page
- Cmd+Shift+F turns Follow on or off
- Cmd+Shift+H hides or shows the panel

Drag the heading to move the panel. It remembers where you left it.

## How to use it

Search for roles and companies that live in paperwork: compliance, legal operations, credit admin, onboarding, claims, Arabic operations. Open a post. Read the page. Then open the company page, its About tab (where the website is listed), and its people, and read again each time. Notes for that company accumulate.

Follow reads again about every 10 seconds, and only while a browser is the front app and the screen has changed. Turn it off when you stop. Each read costs a model call.

## companies.csv

Columns: `company_name`, `email`, `phone_number`, `about`, `website`, `location`, `number_of_employees`, `main_product`, `leverage`, `outreach_message`.

A company saves on its own once it has a name, an about section, a main product, and, if a website was found, a finished website read. The panel shows what is still missing. Low-fit companies do not save on their own. **Save to CSV** saves the company you are looking at right away, whatever is missing.

Each company has one row. If new facts turn up later, such as an email on the contact page, the same row is updated and the outreach message is rewritten. Email and phone are only filled in when they are written on the screen or on the company's site, so they are often blank. Check names and contact details before you write to anyone.

## Files

- `app.py` runs the panel
- `analyze.py` holds the model requests: screen reads, website reads, and the final CSV row
- `website.py` reads a company's website
- `notes.py` stores and merges company notes
- `export.py` writes `companies.csv`
- `data/dossiers.json` holds the notes the panel shows

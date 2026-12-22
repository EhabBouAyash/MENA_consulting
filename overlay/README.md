# Client desk

A panel that sits on top of your screen while you look for clients. You open the job, the company, and the people yourself. When you ask, it photographs the main display — the panel itself is left out, so the page underneath is included — and turns that picture into notes: what the company does, whether it fits the document work, who was actually on the page, and the next place to click.

When the company's own website shows up on screen, the panel reads that website too: the homepage and up to five of its about, product, team, and contact pages. It follows the site's robots.txt and skips sites that ask automated readers to stay out. Once a company has its name, about section, main product, and website read, the panel writes a final outreach message and saves the company to `companies.csv` in this folder.

It does not sign in to LinkedIn, call LinkedIn, click, scroll, or message anyone. When you press Send or Read, the screen text (or, for pages with almost no text, a screenshot) and website text are sent to the model named in `.env` and are not kept.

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

- Cmd+Shift+C reads the page, or sends what Follow collected
- Cmd+Shift+F turns Follow on or off
- Cmd+Shift+H hides or shows the panel

Drag the heading to move the panel. It remembers where you left it.

### Windows

Needs Windows 10 (version 2004 or newer) or Windows 11, and Python 3 from python.org with "Add python.exe to PATH" ticked. Double-click `run.bat` in this folder, or run it from a terminal. The first launch installs the libraries into `.venv` and creates `.env`, the same as on a Mac.

Windows does not ask for screen or keyboard permission. The shortcuts are Ctrl+Shift+C, Ctrl+Shift+F, and Ctrl+Shift+H. While the panel runs, Ctrl+Shift+C no longer opens Chrome's element inspector.

Screen text is read by the OCR engine built into Windows, on your computer. English works out of the box. To read Arabic too, add Arabic under Settings → Time & language → Language & region, or run this once in PowerShell as administrator:

```powershell
Add-WindowsCapability -Online -Name "Language.OCR~~~ar-SA~0.0.1.0"
```

The panel hides itself from screen reads, so it never reads its own notes back. If text reading fails on a machine, Send falls back to sending a picture of the screen.

## How to use it

Search for roles and companies that live in paperwork: compliance, legal operations, credit admin, onboarding, claims, Arabic operations. Turn on Follow, open a post, expand the description, and open the company's About tab (where the website is listed). Then press **Send**. Notes for that company accumulate.

Follow does not call the model. Each time the page changes and then holds still for about a second, it reads the text in the browser window with the system's own text recognition (English and Arabic), on your computer, and keeps the lines it has not seen yet. The panel shows how many screens and words it has collected. **Send** (or Cmd+Shift+C) adds the current screen and sends all of it to the model as text in one request, then starts a fresh collection. **Clear** throws the collection away, for example if you moved to another company without sending. If there is almost no text on screen, such as a page that is mostly images, Send sends a picture instead. Without Follow, **Read this page** reads just the current screen.

## companies.csv

Columns: `company_name`, `fit_measure`, `contacted`, `conversion`, `email`, `phone_number`, `about`, `website`, `location`, `number_of_employees`, `main_product`, `leverage`, `outreach_message`.

`fit_measure` is high, medium, or low, and the panel sets it from how closely your experience matches the company's job description and services. `contacted` and `conversion` are yes or no and are yours to fill in; new rows start at "no", and the panel never overwrites them.

A company saves on its own once it has a name, an about section, a main product, and, if a website was found, a finished website read. The panel shows what is still missing. Low-fit companies do not save on their own. **Save to CSV** saves the company you are looking at right away, whatever is missing.

Each company has one row. If new facts turn up later, such as an email on the contact page, the same row is updated and the outreach message is rewritten. Email and phone are only filled in when they are written on the screen or on the company's site, so they are often blank. Check names and contact details before you write to anyone.

## Files

- `app.py` runs the panel
- `screen.py` takes screen pictures and reads screen text, using `screen_mac.py` or `screen_windows.py`
- `system.py` handles the front app, clipboard, shortcuts, and panel visibility, using `system_mac.py` or `system_windows.py`; `winapi.py` holds the Windows calls both Windows files share
- `run` starts the panel on a Mac, `run.bat` on Windows
- `analyze.py` holds the model requests: screen reads, website reads, and the final CSV row
- `website.py` reads a company's website
- `notes.py` stores and merges company notes
- `export.py` writes `companies.csv`
- `data/dossiers.json` holds the notes the panel shows

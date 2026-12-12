# Client desk

A panel that sits on top of your screen while you look for clients. You open the job, the company, and the people yourself. When you ask, it photographs the main display — the panel itself is left out, so the page underneath is included — and turns that picture into notes: what the company does, whether it fits the document work, who was actually on the page, a short note you could send, and the next place to click.

It does not sign in to LinkedIn, call LinkedIn, click, scroll, or message anyone. Notes stay in `data/` on this computer. The picture is sent to the model named in `.env` and is not kept.

## Setup

From this folder:

```bash
./run
```

`./run` keeps the panel's libraries inside `.venv` in this folder. They are not installed into your system Python, so other projects are left alone.

The first launch creates `.env`. Put your key on the `OPENAI_API_KEY` line. Any OpenAI-compatible endpoint works: set `OPENAI_BASE_URL` and `OVERLAY_MODEL` if you are not using OpenAI directly. `gpt-4o` is the default because it can read small text. Relaunch after saving the key.

macOS will ask for two permissions:

- **Screen Recording** for the app that launched it (Terminal or Cursor). Without this, the picture comes back blank. Quit and run again after allowing it.
- **Accessibility**, if you want the keyboard shortcuts. The buttons work without it.

Shortcuts, while the panel is running:

- Cmd+Shift+C reads the page
- Cmd+Shift+F turns Follow on or off
- Cmd+Shift+H hides or shows the panel

Drag the heading to move the panel. It remembers where you left it.

## How to use it

Search for roles and companies that live in paperwork: compliance, legal operations, credit admin, onboarding, claims, Arabic operations. Open a post. Read the page. Then open the company and its people yourself, and read again. Notes for that company accumulate. A low fit means this page does not show a reason to write; that is a result, not a failure.

Follow reads again about every 10 seconds, and only while a browser is the front app and the screen has changed. Turn it off when you stop. Each read costs a model call.

Copy the note into an email you send yourself. Check the names before you write to anyone. Remove a person the model misread.

## Files

- `app.py` runs the panel
- `analyze.py` is the request that reads the picture
- `notes.py` stores and merges company notes
- `data/dossiers.json` is created on the first useful read

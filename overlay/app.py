import base64
import copy
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import AppKit
import webview
from AppKit import NSEvent, NSEventMaskKeyDown
from Foundation import NSOperationQueue
from PyObjCTools import AppHelper

import analyze
import export
import notes
import screen
import website
from config import COMPANIES_PATH, ENV_PATH, NOTES_PATH, WINDOW_PATH, load_config
from errors import DeskError

# Follow reads once the page has held still this long after a scroll, click, or page change.
SETTLE_SECONDS = 1.2
GLANCE_SECONDS = 0.5
# Read anyway when something on the page never stops moving, such as a video.
MOVING_LIMIT_SECONDS = 8
# Used only when the quick screen check is unavailable.
FOLLOW_SECONDS = 10
NOT_IN_BROWSER = "Follow is on. Click the browser to keep collecting."
# Below this, the screen text is too thin to read, so a picture is sent instead.
MIN_TEXT_WORDS = 20
HOTKEY_GAP = 0.4
BROWSERS = {
    "google chrome",
    "chrome",
    "safari",
    "firefox",
    "arc",
    "brave browser",
    "microsoft edge",
    "edge",
    "orion",
    "vivaldi",
    "dia",
    "chromium",
    "opera",
    "zen browser",
    "zen",
}

NS_COMMAND = 1 << 20
NS_SHIFT = 1 << 17

window = None


def on_main_thread():
    return threading.current_thread() is threading.main_thread()


def in_background(fn, *args):
    threading.Thread(target=fn, args=args, daemon=True).start()


def frontmost_name():
    try:
        from AppKit import NSWorkspace

        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        if app is None:
            return ""
        return str(app.localizedName() or "")
    except Exception:
        return ""


def browser_in_front():
    return frontmost_name().strip().lower() in BROWSERS


def copy_to_clipboard(text):
    subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=False)


def _panel_view():
    from webview.platforms.cocoa import BrowserView

    if window is None:
        return None
    return BrowserView.instances.get(window.uid)


def run_on_main(fn):
    if on_main_thread():
        return fn()
    done = threading.Event()
    box = {}

    def wrapped():
        try:
            box["value"] = fn()
        except Exception as err:
            box["error"] = err
        finally:
            done.set()

    AppHelper.callAfter(wrapped)
    done.wait(2)
    if "error" in box:
        raise box["error"]
    return box.get("value")


def panel_window_number():
    def work():
        view = _panel_view()
        if view is None or view.window is None:
            return None
        number = int(view.window.windowNumber())
        return number or None

    try:
        return run_on_main(work)
    except Exception:
        return None


def set_panel_visible(visible):
    def work():
        view = _panel_view()
        if view is None or view.window is None:
            return
        native = view.window
        if visible:
            native.setLevel_(AppKit.NSStatusWindowLevel)
            native.orderFrontRegardless()
        else:
            native.orderOut_(None)

    try:
        run_on_main(work)
    except Exception as err:
        print(f"client desk: {err}", file=sys.stderr)


def load_window_box():
    try:
        data = json.loads(WINDOW_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    try:
        box = {key: int(data[key]) for key in ("x", "y", "w", "h")}
    except (KeyError, TypeError, ValueError):
        return None
    if not (-2000 < box["x"] < 10000 and 280 <= box["w"] <= 800 and box["h"] >= 320):
        return None
    return box


def save_window_box(x, y):
    if window is None:
        return
    WINDOW_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {"x": int(x), "y": int(y), "w": int(window.width), "h": int(window.height)}
    WINDOW_PATH.write_text(json.dumps(payload), encoding="utf-8")


class Desk:
    def __init__(self, config):
        self.config = config
        self.store = notes.Store(NOTES_PATH)
        self.store_lock = threading.RLock()
        self.csv_lock = threading.Lock()
        self.lock = threading.Lock()
        self.viewing = self.store.state.get("current")
        self.follow = False
        self.ready = False
        self.queued = None
        self.status = "Open a job, a company, or a person. Then read the page."
        self.error = None
        self.user_hidden = False
        self.capturing = False
        self.pending = None
        self.worker_awake = False
        self.site_queue = []
        self.site_awake = False
        self.saving = set()
        self.saved_tick = 0
        self.collected = []
        self.collected_keys = set()
        self.collected_screens = 0
        self.collected_full = False
        self.pos = None
        self.last_hotkey = 0.0
        self.last_finished = 0.0
        self.read_view = None
        self.panel_id = None
        self.stop = threading.Event()

    # Panel state

    def snapshot(self):
        with self.store_lock:
            state = self.store.state
            items = state["items"]
            history = [
                {"id": item_id, "company": items[item_id]["company"], "fit": items[item_id].get("fit", "unclear")}
                for item_id in state["order"]
                if item_id in items
            ]
            viewing = self.viewing if self.viewing in items else state.get("current")
            dossier = items.get(viewing) if viewing else None
            snap = {
                "type": "state",
                "busy": self.capturing,
                "follow": self.follow,
                "status": self.status,
                "error": self.error,
                "viewing": viewing,
                "dossier": dossier,
                "missing": notes.missing_for_save(dossier) if dossier else [],
                "saving": bool(viewing and viewing in self.saving),
                "saved_tick": self.saved_tick,
                "history": history[:20],
                "collected": {"screens": self.collected_screens, "words": self._collected_words()},
            }
            return json.loads(json.dumps(snap, ensure_ascii=False))

    def emit(self, snap=None):
        # evaluate_js waits for the main thread, so calling it from the main thread deadlocks the panel.
        if on_main_thread():
            in_background(self.emit, snap)
            return snap or self.snapshot()
        snap = snap or self.snapshot()
        if not self.ready or window is None:
            self.queued = snap
            return snap
        payload = json.dumps(snap).replace("<", "\\u003c")
        try:
            window.evaluate_js(f"window.desk && window.desk.onEvent({payload})")
        except Exception as err:
            print(f"client desk: {err}", file=sys.stderr)
        return snap

    def set_status(self, text, error=None):
        self.status = text
        self.error = error
        self.emit()

    def bootstrap(self):
        self.ready = True
        snap = self.queued or self.snapshot()
        self.queued = None
        return snap

    # Screen reads

    def request(self, source):
        with self.lock:
            # A pending send must not be swapped for a quick collect.
            if not (source == "collect" and self.pending == "manual"):
                self.pending = source
            if self.worker_awake:
                return
            self.worker_awake = True
        in_background(self._drain)

    def _drain(self):
        while not self.stop.is_set():
            with self.lock:
                source = self.pending
                self.pending = None
                if source is None:
                    self.worker_awake = False
                    return
            self.capture(source)

    def capture(self, source):
        if source == "collect":
            self.collect()
        else:
            self.send()

    # Collected screen text

    def _add_lines(self, lines):
        """Keep lines not seen since the last send. Returns how many were new."""
        added = 0
        with self.lock:
            size = sum(len(line) + 1 for line in self.collected)
            for line in lines:
                key = line.casefold()
                if len(key) < 2 or key in self.collected_keys:
                    continue
                if size + len(line) + 1 > analyze.TEXT_LIMIT:
                    self.collected_full = True
                    break
                self.collected_keys.add(key)
                self.collected.append(line)
                size += len(line) + 1
                added += 1
            if added:
                self.collected_screens += 1
        return added

    def _collected_words(self):
        with self.lock:
            return sum(len(line.split()) for line in self.collected)

    def _clear_collected(self):
        with self.lock:
            self.collected = []
            self.collected_keys = set()
            self.collected_screens = 0
            self.collected_full = False

    def collect(self):
        """Read the text on screen on this Mac and keep the new lines. No model call."""
        if not self.follow:
            return
        if not browser_in_front():
            self.set_status(NOT_IN_BROWSER)
            return
        view = self._glance()
        lines = screen.read_text(BROWSERS, self.panel_id)
        if lines is None:
            self.set_status("Screen text could not be read on this Mac. Read this page still sends a picture.")
            return
        if view:
            self.read_view = view
        added = self._add_lines(lines)
        with self.lock:
            screens, full = self.collected_screens, self.collected_full
        if full:
            self.set_status("Collected all the text one send can hold. Press Send now.")
        elif added:
            self.set_status(
                f"Collected {screens} screen{'s' if screens != 1 else ''}, {self._collected_words():,} words. "
                "Press Send when you have covered the company."
            )
        else:
            self.set_status("Nothing new on this screen.")

    def clear_collected(self):
        self._clear_collected()
        self.set_status("Cleared the collected text.")
        return self.snapshot()

    # Sending to the model

    def send(self):
        self.capturing = True
        self.error = None
        with self.lock:
            screens = self.collected_screens
        self.status = f"Reading {screens + 1} screens of text…" if screens else "Reading the page…"
        self.emit()
        hidden_for_shot = False
        updated_id = None
        try:
            wid = None if self.user_hidden else panel_window_number()
            view = screen.glance(wid)
            lines = screen.read_text(BROWSERS, wid)
            if lines:
                self._add_lines(lines)
            with self.lock:
                text = "\n".join(self.collected)
            with self.store_lock:
                prior = copy.deepcopy(self.store.current_item())
            used_text = self._collected_words() >= MIN_TEXT_WORDS
            if used_text:
                update = analyze.read_text(self.config, text, prior)
            else:
                # Too little text to go on, such as a page that is mostly images: send a picture instead.
                try:
                    image, _ = screen.capture_main_display(exclude_window_id=wid)
                except DeskError:
                    if not wid:
                        raise
                    set_panel_visible(False)
                    hidden_for_shot = True
                    time.sleep(0.25)
                    image, _ = screen.capture_main_display()
                update = analyze.read_page(self.config, base64.b64encode(image).decode("ascii"), prior)
            with self.store_lock:
                item = self.store.apply(update)
                updated_id = item["id"]
                company = item["company"]
            self.viewing = updated_id
            self._clear_collected()
            if view:
                self.read_view = view
            self.error = None
            self.status = f"Updated {company}."
        except DeskError as err:
            self.error = {"code": err.code, "message": err.message}
            self.status = err.message
            if err.code in {"no_key", "auth", "screen"}:
                self.follow = False
        except Exception as err:
            self.error = {"code": "unexpected", "message": str(err)}
            self.status = "Something went wrong reading that page. Try again."
            print(f"client desk: {err}", file=sys.stderr)
        finally:
            self.capturing = False
            self.last_finished = time.time()
            if hidden_for_shot and not self.user_hidden:
                set_panel_visible(True)
            self.emit()
        if updated_id:
            in_background(self.after_update, updated_id)

    def after_update(self, item_id):
        with self.store_lock:
            item = self.store.state["items"].get(item_id)
            wants_site = bool(item) and notes.needs_site_read(item)
        if wants_site:
            self.queue_site(item_id)
        else:
            self.maybe_save(item_id)

    # Website reads

    def queue_site(self, item_id, then_save=False):
        with self.lock:
            if item_id not in [entry[0] for entry in self.site_queue]:
                self.site_queue.append((item_id, then_save))
            if self.site_awake:
                return
            self.site_awake = True
        in_background(self._site_drain)

    def _site_drain(self):
        while not self.stop.is_set():
            with self.lock:
                if not self.site_queue:
                    self.site_awake = False
                    return
                item_id, force = self.site_queue.pop(0)
            self.read_website(item_id)
            self.maybe_save(item_id, force=force)

    def read_website(self, item_id):
        with self.store_lock:
            item = self.store.state["items"].get(item_id)
            if not item or not notes.needs_site_read(item):
                return
            url = item["website"]
            host = website.host_of(url)
            item["site_host"] = host
            item["site_status"] = "reading"
            item["site_error"] = ""
            self.store.save()
            company = item["company"]
        self.set_status(f"Reading {host} for {company}…")

        status, pages, problem = "failed", 0, ""
        try:
            found = website.read_site(url)
            pages = len(found["pages"])
            with self.store_lock:
                prior = copy.deepcopy(self.store.state["items"].get(item_id))
            if prior is None:
                return
            update = analyze.read_site(self.config, prior, found)
            with self.store_lock:
                self.store.merge_into(item_id, update, source="site")
            status = "read"
        except website.SiteError as err:
            status = "blocked" if err.code == "blocked" else "failed"
            problem = err.message
        except DeskError as err:
            problem = err.message
        except Exception as err:
            problem = str(err)[:160]
            print(f"client desk site: {err}", file=sys.stderr)
        finally:
            with self.store_lock:
                live = self.store.state["items"].get(item_id)
                if live is not None:
                    live["site_status"] = status
                    live["site_pages"] = pages
                    live["site_error"] = problem
                    self.store.save()

        if status == "read":
            self.set_status(f"Read {pages} page{'s' if pages != 1 else ''} of {host}.")
        elif status == "blocked":
            self.set_status(f"{host} asks automated readers to stay out, so it was not read.")
        else:
            self.set_status(f"Could not read {host}: {problem}")

    # Saving to companies.csv

    def maybe_save(self, item_id, force=False):
        with self.store_lock:
            item = copy.deepcopy(self.store.state["items"].get(item_id))
        if not item:
            return
        if not force:
            if not notes.ready_to_save(item):
                return
            if item.get("saved_sig") == notes.save_signature(item):
                return
        with self.lock:
            if item_id in self.saving:
                return
            self.saving.add(item_id)
        self.set_status(f"Writing the outreach message for {item['company']}…")
        try:
            final = analyze.finalize(self.config, item)
            with self.store_lock:
                live = self.store.state["items"].get(item_id)
                if live is None:
                    return
                notes.apply_final(live, final)
                row = notes.csv_row(live)
                self.store.save()
            with self.csv_lock:
                result = export.upsert(COMPANIES_PATH, row)
            self.saved_tick += 1
            verb = "Added" if result == "added" else "Updated"
            self.status = f"{verb} {row['company_name']} in companies.csv."
            self.error = None
        except DeskError as err:
            self.status = f"Not saved. {err.message}"
            self.error = {"code": err.code, "message": err.message}
        except OSError as err:
            self.status = f"Could not write companies.csv. Close it if it is open in another app. ({err.strerror})"
            self.error = {"code": "csv", "message": str(err)}
        finally:
            with self.lock:
                self.saving.discard(item_id)
            self.emit()

    def save_company(self):
        item_id = self.viewing
        with self.store_lock:
            item = self.store.state["items"].get(item_id or "")
            wants_site = bool(item) and notes.needs_site_read(item)
        if not item:
            self.set_status("Read a company page first.")
            return self.snapshot()
        if wants_site:
            self.queue_site(item_id, then_save=True)
        else:
            in_background(self.maybe_save, item_id, True)
        return self.snapshot()

    # Follow and shortcuts

    def _glance(self):
        if self.user_hidden:
            return screen.glance()
        if self.panel_id is None:
            self.panel_id = panel_window_number()
        return screen.glance(self.panel_id)

    def follow_loop(self):
        """Collect the screen text when the page changes and then holds still. Nothing goes to the model."""
        last = None
        moved_at = None
        first_change = None
        away = False
        timed_at = 0.0
        while not self.stop.wait(GLANCE_SECONDS):
            if not self.follow:
                last = moved_at = first_change = None
                away = False
                continue
            if not browser_in_front():
                if not away and not self.capturing:
                    self.set_status(NOT_IN_BROWSER)
                away = True
                continue
            away = False
            view = self._glance()
            if view is None:
                if not self.capturing and time.time() - timed_at >= FOLLOW_SECONDS:
                    timed_at = time.time()
                    self.request("collect")
                continue

            now = time.time()
            if last is not None and screen.changed(last, view):
                moved_at = now
            last = view
            if self.read_view is not None and not screen.changed(self.read_view, view):
                first_change = None
                continue
            if first_change is None:
                first_change = now
            if self.capturing:
                continue
            settled = moved_at is None or now - moved_at >= SETTLE_SECONDS
            if settled or now - first_change >= MOVING_LIMIT_SECONDS:
                self.read_view = view
                moved_at = first_change = None
                self.request("collect")

    def on_hotkey(self, name):
        now = time.time()
        if now - self.last_hotkey < HOTKEY_GAP:
            return
        self.last_hotkey = now
        if name == "read":
            self.request("manual")
        elif name == "follow":
            self.toggle_follow()
        elif name == "hide":
            self.toggle_visible()

    def install_shortcuts(self):
        keys = {"c": "read", "f": "follow", "h": "hide"}

        def matched(event):
            try:
                flags = int(event.modifierFlags())
                chars = str(event.charactersIgnoringModifiers() or "")
            except Exception:
                return None
            if flags & NS_COMMAND and flags & NS_SHIFT and len(chars) == 1:
                return keys.get(chars.lower())
            return None

        # These handlers run on the main thread. The work goes to a background
        # thread so the panel can keep redrawing while it happens.
        def watch(event):
            name = matched(event)
            if name:
                in_background(self.on_hotkey, name)
            return event

        def watch_local(event):
            name = matched(event)
            if name:
                in_background(self.on_hotkey, name)
                return None
            return event

        def install():
            try:
                NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(NSEventMaskKeyDown, watch)
                NSEvent.addLocalMonitorForEventsMatchingMask_handler_(NSEventMaskKeyDown, watch_local)
            except Exception as err:
                print(f"client desk shortcuts: {err}", file=sys.stderr)
                in_background(self.set_status, "Keyboard shortcuts are unavailable. The buttons still work.")

        NSOperationQueue.mainQueue().addOperationWithBlock_(install)

    # Panel buttons

    def read_page(self):
        self.request("manual")
        return self.snapshot()

    def toggle_follow(self):
        self.follow = not self.follow
        if self.follow:
            self.user_hidden = False
            self.last_finished = 0
            self.read_view = None
            set_panel_visible(True)
            self.set_status(
                "Following. Scroll or click and pause; the text on screen is collected here, free. "
                "Press Send when you have covered the company."
            )
        else:
            self.set_status("Follow is off. Collected text stays until you send or clear it.")
        return self.snapshot()

    def hide_panel(self):
        self.user_hidden = True
        self.follow = False
        set_panel_visible(False)
        return self.snapshot()

    def toggle_visible(self):
        if self.user_hidden:
            self.user_hidden = False
            set_panel_visible(True)
            self.set_status("Panel is back.")
        else:
            self.hide_panel()
        return self.snapshot()

    def drag_by(self, dx, dy):
        if window is None:
            return None
        if self.pos is None:
            self.pos = (int(window.x), int(window.y))
        x = self.pos[0] + int(dx)
        y = self.pos[1] + int(dy)
        self.pos = (x, y)
        window.move(x, y)
        return None

    def drag_end(self):
        if window is not None:
            x, y = self.pos if self.pos is not None else (window.x, window.y)
            save_window_box(x, y)
        return None

    def open_dossier(self, dossier_id):
        with self.store_lock:
            if dossier_id in self.store.state["items"]:
                self.viewing = dossier_id
        return self.emit()

    def remove_person(self, name):
        if self.viewing:
            with self.store_lock:
                self.store.remove_person(self.viewing, name)
            self.status = "Removed."
        return self.emit()

    def delete_dossier(self):
        if not self.viewing:
            return self.snapshot()
        with self.store_lock:
            self.store.delete(self.viewing)
            self.viewing = self.store.state.get("current")
        self.status = "Removed from the desk. Its row in companies.csv stays."
        return self.emit()

    def copy_note(self):
        with self.store_lock:
            item = self.store.state["items"].get(self.viewing or "")
            text = (item or {}).get("outreach") or ""
        if not text:
            self.set_status("There is no note to copy yet.")
            return self.snapshot()
        copy_to_clipboard(text)
        self.set_status("Copied the outreach message.")
        return self.snapshot()

    def copy_briefing(self):
        with self.store_lock:
            text = notes.briefing_text(self.store.state["items"].get(self.viewing or ""))
        if not text:
            self.set_status("Nothing to copy yet.")
            return self.snapshot()
        copy_to_clipboard(text)
        self.set_status("Copied the briefing.")
        return self.snapshot()

    def reveal_csv(self):
        if COMPANIES_PATH.exists():
            subprocess.run(["open", "-R", str(COMPANIES_PATH)], check=False)
        else:
            self.set_status("companies.csv is created when the first company is saved.")
        return self.snapshot()

    def reveal_env(self):
        if not ENV_PATH.exists():
            example = ENV_PATH.with_name(".env.example")
            ENV_PATH.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
        subprocess.run(["open", "-R", str(ENV_PATH)], check=False)
        self.set_status("The key file is selected in Finder. Edit it, save, and relaunch.")
        return self.snapshot()

    def open_privacy(self, pane):
        urls = {
            "screen": "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture",
            "accessibility": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
        }
        url = urls.get(pane)
        if url:
            subprocess.run(["open", url], check=False)
        return self.snapshot()

    def quit(self):
        """Stop background work, let the button click finish, then close.

        Closing inside this call freezes the panel: the click is still waiting
        for a reply, and tearing the window down at the same time leaves both
        sides waiting on each other.
        """
        self.shutdown()
        in_background(self._close_when_idle)
        return None

    def _close_when_idle(self):
        time.sleep(0.25)
        if window is None:
            return
        try:
            window.destroy()
        except Exception as err:
            print(f"client desk: {err}", file=sys.stderr)

    def shutdown(self):
        self.follow = False
        self.stop.set()

    def recover(self):
        """Clear a website read that was cut off when the panel last closed."""
        with self.store_lock:
            changed = False
            for item in self.store.state["items"].values():
                if item.get("site_status") == "reading":
                    item["site_status"] = ""
                    item["site_host"] = ""
                    changed = True
            if changed:
                self.store.save()


class Api:
    def __init__(self, desk):
        self.desk = desk

    def bootstrap(self):
        return self.desk.bootstrap()

    def read_page(self):
        return self.desk.read_page()

    def toggle_follow(self):
        return self.desk.toggle_follow()

    def hide_panel(self):
        return self.desk.hide_panel()

    def drag_by(self, dx, dy):
        return self.desk.drag_by(dx, dy)

    def drag_end(self):
        return self.desk.drag_end()

    def open_dossier(self, dossier_id):
        return self.desk.open_dossier(dossier_id)

    def remove_person(self, name):
        return self.desk.remove_person(name)

    def delete_dossier(self):
        return self.desk.delete_dossier()

    def save_company(self):
        return self.desk.save_company()

    def clear_collected(self):
        return self.desk.clear_collected()

    def reveal_csv(self):
        return self.desk.reveal_csv()

    def copy_note(self):
        return self.desk.copy_note()

    def copy_briefing(self):
        return self.desk.copy_briefing()

    def reveal_env(self):
        return self.desk.reveal_env()

    def open_privacy(self, pane):
        return self.desk.open_privacy(pane)

    def quit(self):
        return self.desk.quit()


def place_window():
    saved = load_window_box()
    if saved:
        window.resize(saved["w"], saved["h"])
        window.move(saved["x"], saved["y"])
        return saved["x"], saved["y"]
    screens = webview.screens or []
    if not screens:
        return None
    primary = next((item for item in screens if item.x == 0 and item.y == 0), screens[0])
    width, height = 400, max(520, min(860, int(primary.height) - 96))
    x = int(primary.width) - width - 16
    y = 36
    window.resize(width, height)
    window.move(x, y)
    return x, y


def main():
    global window
    config = load_config()
    desk = Desk(config)
    desk.recover()
    api = Api(desk)

    def on_start():
        desk.pos = place_window()
        desk.install_shortcuts()
        in_background(desk.follow_loop)

    def on_closing():
        desk.shutdown()
        return True

    panel = Path(__file__).resolve().parent / "panel" / "index.html"
    window = webview.create_window(
        "Client desk",
        url=panel.as_uri(),
        js_api=api,
        width=400,
        height=760,
        resizable=True,
        frameless=True,
        easy_drag=False,
        on_top=True,
        shadow=True,
        background_color="#f7f8fa",
        text_select=True,
        min_size=(340, 480),
    )
    window.events.closing += on_closing
    webview.start(on_start)


if __name__ == "__main__":
    main()

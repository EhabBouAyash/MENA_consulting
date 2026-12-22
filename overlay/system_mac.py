"""macOS pieces of the panel: the front app, the clipboard, panel visibility, shortcuts, and Finder."""
import subprocess
import sys
import threading

import AppKit
from AppKit import NSEvent, NSEventMaskKeyDown
from Foundation import NSOperationQueue
from PyObjCTools import AppHelper

NAME = "mac"
SHORTCUT = "Cmd+Shift"
FILE_MANAGER = "Finder"
# App names as macOS shows them.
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


def _in_background(fn, *args):
    threading.Thread(target=fn, args=args, daemon=True).start()


def front_app():
    try:
        app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
        if app is None:
            return ""
        return str(app.localizedName() or "").strip().lower()
    except Exception:
        return ""


def browser_in_front():
    return front_app() in BROWSERS


def copy_to_clipboard(text):
    subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=False)


def _panel_view(window):
    from webview.platforms.cocoa import BrowserView

    if window is None:
        return None
    return BrowserView.instances.get(window.uid)


def _run_on_main(fn):
    if threading.current_thread() is threading.main_thread():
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


def panel_id(window):
    """The panel's window number, so screen pictures can leave it out."""

    def work():
        view = _panel_view(window)
        if view is None or view.window is None:
            return None
        number = int(view.window.windowNumber())
        return number or None

    try:
        return _run_on_main(work)
    except Exception:
        return None


def prepare_panel(window):
    """macOS leaves the panel out of pictures by window number, so nothing to set up."""
    return True


def set_panel_visible(window, visible):
    def work():
        view = _panel_view(window)
        if view is None or view.window is None:
            return
        native = view.window
        if visible:
            native.setLevel_(AppKit.NSStatusWindowLevel)
            native.orderFrontRegardless()
        else:
            native.orderOut_(None)

    try:
        _run_on_main(work)
    except Exception as err:
        print(f"client desk: {err}", file=sys.stderr)


def install_shortcuts(on_key, on_error):
    """Cmd+Shift+C, F, and H call on_key("read" | "follow" | "hide") on a background thread."""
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
            _in_background(on_key, name)
        return event

    def watch_local(event):
        name = matched(event)
        if name:
            _in_background(on_key, name)
            return None
        return event

    def install():
        try:
            NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(NSEventMaskKeyDown, watch)
            NSEvent.addLocalMonitorForEventsMatchingMask_handler_(NSEventMaskKeyDown, watch_local)
        except Exception as err:
            print(f"client desk shortcuts: {err}", file=sys.stderr)
            _in_background(on_error)

    NSOperationQueue.mainQueue().addOperationWithBlock_(install)


def reveal(path):
    subprocess.run(["open", "-R", str(path)], check=False)


def open_privacy(pane):
    urls = {
        "screen": "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture",
        "accessibility": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
    }
    url = urls.get(pane)
    if url:
        subprocess.run(["open", url], check=False)

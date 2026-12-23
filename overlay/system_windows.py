"""Windows pieces of the panel: the front app, the clipboard, panel visibility, shortcuts, and File Explorer."""
import ctypes
import subprocess
import sys
import threading
from ctypes import wintypes

import winapi

NAME = "windows"
SHORTCUT = "Ctrl+Shift"
FILE_MANAGER = "File Explorer"
# Program names, as in chrome.exe, without ".exe".
BROWSERS = {
    "chrome",
    "msedge",
    "firefox",
    "brave",
    "opera",
    "vivaldi",
    "arc",
    "chromium",
    "zen",
    "librewolf",
    "waterfox",
}
PANEL_TITLE = "Client desk"

MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312

user32 = winapi.user32
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]


def front_app():
    return winapi.foreground_name()


def browser_in_front():
    return front_app() in BROWSERS


def copy_to_clipboard(text):
    if not winapi.set_clipboard(text):
        print("client desk: the clipboard was busy", file=sys.stderr)


def _form(window):
    try:
        return window.native
    except Exception:
        return None


def panel_id(window):
    form = _form(window)
    try:
        return int(form.Handle.ToInt64()) or None
    except Exception:
        return winapi.find_window(PANEL_TITLE)


def prepare_panel(window):
    """Keep a taskbar button, and leave the panel out of screen captures so it never reads itself."""
    form = _form(window)
    try:
        if form is not None:
            form.ShowInTaskbar = True
    except Exception:
        pass
    hwnd = panel_id(window)
    if winapi.exclude_from_capture(hwnd):
        return True
    # Some Windows builds only accept this from the thread that owns the window.
    try:
        from System import Action

        result = {}
        form.Invoke(Action(lambda: result.update(ok=winapi.exclude_from_capture(hwnd))))
        return bool(result.get("ok"))
    except Exception:
        return False


def set_panel_visible(window, visible):
    """Show or hide with the Windows API. pywebview's hide() waits on the UI thread and can freeze the panel."""
    hwnd = panel_id(window)
    try:
        if visible:
            winapi.show_window(hwnd)
            try:
                window.on_top = True
            except Exception:
                pass
        else:
            winapi.hide_window(hwnd)
    except Exception as err:
        print(f"client desk: {err}", file=sys.stderr)


def install_shortcuts(on_key, on_error):
    """Ctrl+Shift+C, F, and H call on_key("read" | "follow" | "hide") on a background thread.

    Hotkeys belong to the thread that registers them, so that thread also waits for them.
    """
    keys = {1: ("C", "read"), 2: ("F", "follow"), 3: ("H", "hide")}

    def listen():
        registered = [
            hotkey
            for hotkey, (letter, _) in keys.items()
            if user32.RegisterHotKey(None, hotkey, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, ord(letter))
        ]
        if len(registered) < len(keys):
            on_error()
        if not registered:
            return
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_HOTKEY and message.wParam in keys:
                name = keys[message.wParam][1]
                threading.Thread(target=on_key, args=(name,), daemon=True).start()

    threading.Thread(target=listen, daemon=True, name="client-desk-hotkeys").start()


def reveal(path):
    subprocess.run(["explorer", f"/select,{path}"], check=False)


def open_privacy(pane):
    """Windows does not ask for screen or keyboard permission, so there is no setting to open."""
    return None

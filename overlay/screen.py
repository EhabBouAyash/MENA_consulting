import subprocess
import tempfile
from hashlib import sha256
from pathlib import Path

from PIL import Image

from errors import DeskError

SCREEN_HELP = (
    "The screen could not be read. Allow Screen Recording for the app that launched this "
    "(Terminal or Cursor) under System Settings → Privacy & Security → Screen Recording, "
    "then quit and run it again."
)


def _chrome_insets():
    try:
        from AppKit import NSScreen
    except Exception:
        return 0, 0
    screen = NSScreen.mainScreen()
    if screen is None:
        return 0, 0
    scale = float(screen.backingScaleFactor() or 1)
    frame = screen.frame()
    visible = screen.visibleFrame()
    menu = (frame.origin.y + frame.size.height) - (visible.origin.y + visible.size.height)
    dock = visible.origin.y - frame.origin.y
    side_dock = (frame.size.width - visible.size.width) > 20
    top = max(0, int(round(menu * scale)))
    bottom = 0 if side_dock else max(0, int(round(max(dock, 0) * scale)))
    return top, bottom


def _prepare(raw_path, dest_path):
    with Image.open(raw_path) as image:
        image = image.convert("RGB")
        width, height = image.size
        top, bottom = _chrome_insets()
        if top > height * 0.2:
            top = 0
        if bottom > height * 0.25:
            bottom = 0
        if top + bottom < height - 100 and (top or bottom):
            image = image.crop((0, top, width, height - bottom))
        image.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
        image.save(dest_path, "JPEG", quality=60, optimize=True)


def _capture_with_screencapture(path):
    result = subprocess.run(
        ["screencapture", "-x", "-m", str(path)],
        capture_output=True,
        text=True,
        timeout=20,
    )
    failed = result.returncode != 0 or not path.exists() or path.stat().st_size < 1000
    if failed:
        detail = " ".join((result.stderr or result.stdout or "").split())
        message = SCREEN_HELP if not detail else f"{SCREEN_HELP} ({detail[:180]})"
        raise DeskError("screen", message)


def _capture_below(window_id, path):
    """Photograph the main display, leaving out the panel so the page under it is included."""
    try:
        import Quartz
        from AppKit import NSBitmapImageFileTypePNG, NSBitmapImageRep, NSScreen

        frame = NSScreen.mainScreen().frame()
        image = Quartz.CGWindowListCreateImage(
            Quartz.CGRectMake(0, 0, frame.size.width, frame.size.height),
            Quartz.kCGWindowListOptionOnScreenBelowWindow,
            int(window_id),
            Quartz.kCGWindowImageDefault,
        )
        if image is None or Quartz.CGImageGetWidth(image) < 10:
            raise DeskError("screen", SCREEN_HELP)
        rep = NSBitmapImageRep.alloc().initWithCGImage_(image)
        data = None if rep is None else rep.representationUsingType_properties_(NSBitmapImageFileTypePNG, None)
        if data is None or not data.writeToFile_atomically_(str(path), True):
            raise DeskError("screen", SCREEN_HELP)
    except DeskError:
        raise
    except Exception as err:
        raise DeskError("screen", SCREEN_HELP) from err


def capture_main_display(exclude_window_id=None):
    """Return JPEG bytes of the main display, and a hash of those bytes."""
    raw = Path(tempfile.mkstemp(prefix="client-desk-", suffix=".png")[1])
    prepared = Path(tempfile.mkstemp(prefix="client-desk-", suffix=".jpg")[1])
    try:
        if exclude_window_id:
            _capture_below(exclude_window_id, raw)
        else:
            _capture_with_screencapture(raw)
        _prepare(raw, prepared)
        data = prepared.read_bytes()
        if len(data) < 1000:
            raise DeskError("screen", SCREEN_HELP)
        return data, sha256(data).hexdigest()
    finally:
        raw.unlink(missing_ok=True)
        prepared.unlink(missing_ok=True)

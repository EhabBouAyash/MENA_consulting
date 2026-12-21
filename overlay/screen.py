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


GLANCE_SIZE = (96, 60)


def glance(exclude_window_id=None):
    """A tiny grayscale copy of the main display for spotting change, or None if it cannot be taken.

    Nothing leaves the machine; this only decides when a real read is worth sending.
    """
    try:
        import Quartz
        from AppKit import NSScreen

        frame = NSScreen.mainScreen().frame()
        if exclude_window_id:
            option, relative = Quartz.kCGWindowListOptionOnScreenBelowWindow, int(exclude_window_id)
        else:
            option, relative = Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID
        image = Quartz.CGWindowListCreateImage(
            Quartz.CGRectMake(0, 0, frame.size.width, frame.size.height),
            option,
            relative,
            Quartz.kCGWindowImageNominalResolution,
        )
        if image is None:
            return None
        width, height = Quartz.CGImageGetWidth(image), Quartz.CGImageGetHeight(image)
        if width < 10 or height < 10:
            return None
        data = Quartz.CGDataProviderCopyData(Quartz.CGImageGetDataProvider(image))
        stride = Quartz.CGImageGetBytesPerRow(image)
        picture = Image.frombuffer("RGBA", (width, height), bytes(data), "raw", "BGRA", stride, 1)
        return picture.convert("L").resize(GLANCE_SIZE, Image.Resampling.BOX).tobytes()
    except Exception:
        return None


def changed(before, after, share=0.01, level=16):
    """True when more than `share` of the glance moved by more than `level` brightness steps.

    The thresholds ignore a blinking caret, a hover highlight, or the menu bar clock.
    """
    if not before or not after or len(before) != len(after):
        return True
    moved = sum(1 for a, b in zip(before, after) if abs(a - b) > level)
    return moved > len(before) * share


def _front_window(owners):
    """The frontmost normal window whose app name is in `owners`, or None."""
    import Quartz

    windows = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
        Quartz.kCGNullWindowID,
    ) or []
    for info in windows:
        if int(info.get("kCGWindowLayer", 1)) != 0:
            continue
        if str(info.get("kCGWindowOwnerName") or "").strip().lower() not in owners:
            continue
        bounds = info.get("kCGWindowBounds") or {}
        if float(bounds.get("Height", 0)) < 200 or float(bounds.get("Width", 0)) < 300:
            continue
        return int(info["kCGWindowNumber"])
    return None


def _text_image(owners, exclude_window_id):
    import Quartz
    from AppKit import NSScreen

    window_id = _front_window(owners) if owners else None
    if window_id:
        return Quartz.CGWindowListCreateImage(
            Quartz.CGRectNull,
            Quartz.kCGWindowListOptionIncludingWindow,
            window_id,
            Quartz.kCGWindowImageBoundsIgnoreFraming | Quartz.kCGWindowImageBestResolution,
        )
    frame = NSScreen.mainScreen().frame()
    if exclude_window_id:
        option, relative = Quartz.kCGWindowListOptionOnScreenBelowWindow, int(exclude_window_id)
    else:
        option, relative = Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID
    image = Quartz.CGWindowListCreateImage(
        Quartz.CGRectMake(0, 0, frame.size.width, frame.size.height), option, relative, Quartz.kCGWindowImageDefault
    )
    top, _ = _chrome_insets()
    if image is not None and 0 < top < Quartz.CGImageGetHeight(image) * 0.2:
        width, height = Quartz.CGImageGetWidth(image), Quartz.CGImageGetHeight(image)
        image = Quartz.CGImageCreateWithImageInRect(image, Quartz.CGRectMake(0, top, width, height - top))
    return image


def read_text(owners=(), exclude_window_id=None):
    """Lines of text on screen, top to bottom, read on this Mac. Nothing is sent anywhere.

    Reads the frontmost window of an app in `owners` (the browser) when one is on screen,
    otherwise the main display without the panel. Returns None when text recognition is unavailable.
    """
    try:
        import Vision

        image = _text_image(set(owners), exclude_window_id)
        if image is None:
            return None
        request = Vision.VNRecognizeTextRequest.alloc().init()
        request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        request.setRecognitionLanguages_(["en-US", "ar-SA"])
        request.setUsesLanguageCorrection_(True)
        handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(image, None)
        ok, _ = handler.performRequests_error_([request], None)
        if not ok:
            return None
        found = []
        for observation in request.results() or []:
            candidates = observation.topCandidates_(1)
            if not candidates:
                continue
            text = " ".join(str(candidates[0].string()).split())
            if text:
                box = observation.boundingBox()
                # Vision measures from the bottom-left; sort into reading order from the top.
                found.append((round(1 - box.origin.y - box.size.height, 2), box.origin.x, text))
        found.sort()
        return [text for _, _, text in found]
    except Exception:
        return None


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

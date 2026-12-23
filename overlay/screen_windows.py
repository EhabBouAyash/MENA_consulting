"""Screen pictures and text reading on Windows.

Text is read by the OCR engine built into Windows 10 and 11, on this computer. Nothing is sent anywhere.
The panel is left out of every capture by winapi.exclude_from_capture, set when the panel opens.
"""
import asyncio
import concurrent.futures
import io
import re
import sys
import traceback
from hashlib import sha256

from PIL import Image, ImageGrab

import winapi
from errors import DeskError

SCREEN_HELP = "The screen could not be read. Make sure the screen is unlocked and on, then try again."
GLANCE_SIZE = (96, 60)
ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")

# Windows OCR runs on one long-lived thread, so its COM setup never touches the panel's own thread.
_ocr_thread = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="client-desk-ocr")
_engines = None
_last_error = ""


def last_error():
    return _last_error


def _grab(box=None):
    with winapi.physical_pixels():
        return ImageGrab.grab(bbox=box, all_screens=box is not None)


def glance(exclude_window_id=None):
    """A tiny grayscale copy of the main display for spotting change, or None if it cannot be taken."""
    try:
        return _grab().convert("L").resize(GLANCE_SIZE, Image.Resampling.BOX).tobytes()
    except Exception:
        return None


def capture_main_display(exclude_window_id=None):
    """Return JPEG bytes of the main display, and a hash of those bytes."""
    try:
        image = _grab().convert("RGB")
    except OSError as err:
        raise DeskError("screen", SCREEN_HELP) from err
    image.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=60, optimize=True)
    data = out.getvalue()
    if len(data) < 1000:
        raise DeskError("screen", SCREEN_HELP)
    return data, sha256(data).hexdigest()


def read_text(owners=(), exclude_window_id=None):
    """Lines of text on screen, top to bottom, read on this computer.

    Reads the frontmost window of a program in `owners` (the browser) when one is on screen,
    otherwise the main display. Returns None when text recognition is unavailable.
    """
    global _last_error
    try:
        hwnd = winapi.front_window_of(set(owners)) if owners else None
        box = winapi.window_box(hwnd) if hwnd else None
        try:
            image = _grab(box) if box else _grab()
        except Exception:
            image = _grab()
        lines = _ocr_thread.submit(_read, image).result(timeout=30)
        if lines is None:
            _last_error = _last_error or "Windows text reading is not available."
        else:
            _last_error = ""
        return lines
    except Exception as err:
        _last_error = str(err) or err.__class__.__name__
        traceback.print_exc()
        return None


def _make_engines(OcrEngine, Language):
    """English and Arabic engines when both language packs are installed.

    Each engine keeps only the lines in its own script, since an English engine turns Arabic into noise.
    """

    def engine(tag):
        language = Language(tag)
        return OcrEngine.try_create_from_language(language) if OcrEngine.is_language_supported(language) else None

    english = engine("en-US") or OcrEngine.try_create_from_user_profile_languages()
    arabic = engine("ar-SA")
    if english and arabic:
        return [(False, english), (True, arabic)]
    return [(None, found) for found in (english, arabic) if found]


async def _recognize(engine, bitmap):
    return await engine.recognize_async(bitmap)


def _read(image):
    global _engines, _last_error
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter

    if _engines is None:
        _engines = _make_engines(OcrEngine, Language)
    if not _engines:
        _last_error = "Windows has no text-reading language installed. Add English in Language settings."
        return None

    # Windows OCR misses small print on standard-resolution screens; doubling the size helps.
    scale = 2 if image.width < 2000 else 1
    if scale > 1:
        image = image.resize((image.width * scale, image.height * scale), Image.Resampling.LANCZOS)
    limit = int(getattr(OcrEngine, "max_image_dimension", 10000) or 10000)
    if max(image.size) > limit:
        image.thumbnail((limit, limit), Image.Resampling.LANCZOS)
        scale = 1
    # Proven pywinrt path: RGBA bytes, and a list of ints on builds that reject raw bytes.
    image = image.convert("RGBA")
    pixels = image.tobytes()
    writer = DataWriter()
    try:
        writer.write_bytes(pixels)
    except TypeError:
        writer.write_bytes(list(pixels))
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        writer.detach_buffer(), BitmapPixelFormat.RGBA8, image.width, image.height
    )

    found = []
    for keep_arabic, engine in _engines:
        result = asyncio.run(_recognize(engine, bitmap))
        for line in result.lines:
            text = " ".join(str(line.text).split())
            if not text:
                continue
            if keep_arabic is not None and bool(ARABIC.search(text)) != keep_arabic:
                continue
            words = list(line.words)
            top = min(word.bounding_rect.y for word in words) if words else 0
            left = min(word.bounding_rect.x for word in words) if words else 0
            found.append((round(top / (12 * scale)), left, text))
    found.sort()
    return [text for _, _, text in found]

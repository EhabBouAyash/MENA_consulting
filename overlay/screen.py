"""Screen pictures and on-device text reading, with one version per operating system.

Each version provides glance, read_text, and capture_main_display with the same behaviour.
"""
import sys

if sys.platform == "win32":
    from screen_windows import capture_main_display, glance, read_text
else:
    from screen_mac import capture_main_display, glance, read_text

__all__ = ["capture_main_display", "changed", "glance", "read_text"]


def changed(before, after, share=0.01, level=16):
    """True when more than `share` of the glance moved by more than `level` brightness steps.

    The thresholds ignore a blinking caret, a hover highlight, or a clock ticking.
    """
    if not before or not after or len(before) != len(after):
        return True
    moved = sum(1 for a, b in zip(before, after) if abs(a - b) > level)
    return moved > len(before) * share

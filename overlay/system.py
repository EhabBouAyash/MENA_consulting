"""Operating-system pieces of the panel, with one version for macOS and one for Windows."""
import sys

if sys.platform == "win32":
    from system_windows import (
        BROWSERS, FILE_MANAGER, NAME, SHORTCUT, browser_in_front, copy_to_clipboard, install_shortcuts,
        open_privacy, panel_id, prepare_panel, reveal, set_panel_visible,
    )
else:
    from system_mac import (
        BROWSERS, FILE_MANAGER, NAME, SHORTCUT, browser_in_front, copy_to_clipboard, install_shortcuts,
        open_privacy, panel_id, prepare_panel, reveal, set_panel_visible,
    )

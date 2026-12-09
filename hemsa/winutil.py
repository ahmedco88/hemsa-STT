"""Windows plumbing: no-activate windows, screen-edge snap, single instance, autostart.
The no-activate pattern (including the GetParent redirect for overrideredirect Tk
windows) is proven in a sibling project.
"""

import ctypes
import sys
from pathlib import Path

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008


def set_noactivate(win) -> None:
    """Clicking this Tk window must not steal keyboard focus from the text field the
    user is dictating into - this is the load-bearing detail of the whole app.
    WS_EX_TOOLWINDOW also keeps it out of Alt+Tab."""
    try:
        user32 = ctypes.windll.user32
        hwnd = win.winfo_id()
        parent = user32.GetParent(hwnd)   # overrideredirect Tk: real top-level is the parent
        target = parent if parent else hwnd
        ex = user32.GetWindowLongW(target, GWL_EXSTYLE)
        user32.SetWindowLongW(target, GWL_EXSTYLE, ex | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
    except Exception:
        pass


def work_area() -> tuple[int, int, int, int]:
    """Primary monitor work area (excludes taskbar): left, top, right, bottom."""
    class RECT(ctypes.Structure):
        _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long),
                    ("r", ctypes.c_long), ("b", ctypes.c_long)]
    rect = RECT()
    if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):  # SPI_GETWORKAREA
        return rect.l, rect.t, rect.r, rect.b
    return 0, 0, 1920, 1040


def _top_level_hwnd(win) -> int:
    """The real Win32 top-level behind a Tk window. An overrideredirect Toplevel
    is a CHILD of the window Windows actually owns, so every ctypes call about it
    has to go through GetParent first."""
    user32 = ctypes.windll.user32
    hwnd = win.winfo_id()
    parent = user32.GetParent(hwnd)
    return parent if parent else hwnd


def is_window_visible(win) -> bool:
    """Does Windows consider this window shown? Deliberately NOT Tk's state():
    an exclusive-fullscreen app, a session lock or a display change can have the
    OS hide a topmost tool window without Tk ever hearing about it, and Tk then
    keeps reporting "normal" for a window that is not on screen."""
    try:
        return bool(ctypes.windll.user32.IsWindowVisible(_top_level_hwnd(win)))
    except Exception:
        return True                     # unknown: never hide something on a guess


def ensure_topmost(win) -> bool:
    """Put the window back in the always-on-top band if Windows took it out.
    Returns True when it had to. An ordinary window can only cover the orb once
    WS_EX_TOPMOST is gone, and Tk is never told when that happens (a visible
    window with the flag cleared looks "normal" to both Tk and IsWindowVisible).
    SWP_NOACTIVATE so re-pinning never steals focus from the text field."""
    try:
        user32 = ctypes.windll.user32
        hwnd = _top_level_hwnd(win)
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST:
            return False
        # HWND_TOPMOST = -1, as a pointer: a bare -1 goes over as a 32-bit int
        # on 64-bit Python and Windows rejects it (ERROR_INVALID_WINDOW_HANDLE).
        # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
        return bool(user32.SetWindowPos(hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0,
                                        0x0001 | 0x0002 | 0x0010))
    except Exception:
        return False


WS_CAPTION = 0x00C00000


def fullscreen_over(win) -> bool:
    """Is the foreground window a fullscreen app (a YouTube video, a game, a
    slideshow) on the same monitor as `win`? Fullscreen = covers the WHOLE
    monitor and has no title bar. The title-bar test is what keeps an ordinary
    maximised window out when the taskbar auto-hides (it covers the monitor
    too, but keeps its caption); the desktop itself is excluded by class."""
    class RECT(ctypes.Structure):
        _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long),
                    ("r", ctypes.c_long), ("b", ctypes.c_long)]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", RECT),
                    ("rcWork", RECT), ("dwFlags", ctypes.c_ulong)]
    try:
        user32 = ctypes.windll.user32
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        user32.MonitorFromWindow.restype = ctypes.c_void_p
        fg = user32.GetForegroundWindow()
        if not fg:
            return False
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(ctypes.c_void_p(fg), cls, 64)
        if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd"):
            return False
        if user32.GetWindowLongW(ctypes.c_void_p(fg), -16) & WS_CAPTION == WS_CAPTION:
            return False                                       # GWL_STYLE
        mon = user32.MonitorFromWindow(ctypes.c_void_p(fg), 2)  # NEAREST
        if mon != user32.MonitorFromWindow(ctypes.c_void_p(_top_level_hwnd(win)), 2):
            return False                # fullscreen on ANOTHER monitor: leave the orb
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        r = RECT()
        if not (user32.GetMonitorInfoW(ctypes.c_void_p(mon), ctypes.byref(mi))
                and user32.GetWindowRect(ctypes.c_void_p(fg), ctypes.byref(r))):
            return False
        m = mi.rcMonitor
        return r.l <= m.l and r.t <= m.t and r.r >= m.r and r.b >= m.b
    except Exception:
        return False                    # unknown: keep the orb, never hide on a guess


def virtual_bounds() -> tuple[int, int, int, int]:
    """The whole desktop across every monitor: left, top, right, bottom.

    work_area() is the PRIMARY monitor only, so it cannot answer "is this window
    still somewhere the user can see it?" on a multi-monitor setup.
    """
    try:
        gsm = ctypes.windll.user32.GetSystemMetrics
        left, top = gsm(76), gsm(77)                # SM_X/YVIRTUALSCREEN
        return left, top, left + gsm(78), top + gsm(79)
    except Exception:
        return work_area()


def on_screen(x: int, y: int, w: int, h: int, need: int = 20) -> bool:
    """True when at least `need` px of the window in both axes sits inside the
    virtual desktop, i.e. enough of it is left to see and to grab."""
    left, top, right, bottom = virtual_bounds()
    return (min(x + w, right) - max(x, left) >= need
            and min(y + h, bottom) - max(y, top) >= need)


def has_caret(hwnd: int) -> bool:
    """True when the given window's thread currently owns a text caret, i.e. the
    user is very likely focused in a text field.

    Only ever used to SUPPRESS the rescue copy chip, never to trigger it: apps
    that draw their own caret (Chromium, Electron, some Qt) report nothing here,
    and the safe answer to "not sure" is to offer the chip.
    """
    class GUITHREADINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("flags", ctypes.c_uint),
                    ("hwndActive", ctypes.c_void_p), ("hwndFocus", ctypes.c_void_p),
                    ("hwndCapture", ctypes.c_void_p), ("hwndMenuOwner", ctypes.c_void_p),
                    ("hwndMoveSize", ctypes.c_void_p), ("hwndCaret", ctypes.c_void_p),
                    ("rcCaret", ctypes.c_long * 4)]
    try:
        user32 = ctypes.windll.user32
        if not hwnd:
            return False
        tid = user32.GetWindowThreadProcessId(hwnd, None)
        info = GUITHREADINFO()
        info.cbSize = ctypes.sizeof(GUITHREADINFO)
        if not user32.GetGUIThreadInfo(tid, ctypes.byref(info)):
            return False
        return bool(info.hwndCaret) or bool(info.flags & 0x00000001)   # GUI_CARETBLINKING
    except Exception:
        return False


def snap_to_edge(x: int, y: int, w: int, h: int, margin: int = 8) -> tuple[int, int]:
    """Clamp inside the work area, then stick to the nearest screen edge."""
    left, top, right, bottom = work_area()
    x = max(left + margin, min(x, right - w - margin))
    y = max(top + margin, min(y, bottom - h - margin))
    dists = {
        "left": x - left, "right": right - (x + w),
        "top": y - top, "bottom": bottom - (y + h),
    }
    edge = min(dists, key=dists.get)
    if edge == "left":
        x = left + margin
    elif edge == "right":
        x = right - w - margin
    elif edge == "top":
        y = top + margin
    else:
        y = bottom - h - margin
    return x, y


def place_near_tray(win, width: int, height: int, margin: int = 16) -> None:
    """Opens a Toplevel anchored bottom-right, near the tray icon, instead of
    tkinter's default (screen centre-ish) which read as 'miles from the tray'."""
    _left, _top, right, bottom = work_area()
    win.geometry(f"{width}x{height}+{right - width - margin}+{bottom - height - margin}")


def foreground_window() -> int:
    """HWND of the window the user is working in. 0 if none, or if it is one of
    OUR windows (an orb click that somehow activated us is not a paste target)."""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        import os
        if pid.value == os.getpid():
            return 0
        return hwnd
    except Exception:
        return 0


def focus_window(hwnd: int) -> bool:
    """Put hwnd back in the foreground so a Ctrl+V lands in it. True when the
    target is (or becomes) the foreground window.

    Windows refuses SetForegroundWindow from a background process, so attach to
    the current foreground thread's input state first; a synthetic Alt tap is
    the documented fallback that lifts the same restriction.
    """
    user32 = ctypes.windll.user32
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    if user32.GetForegroundWindow() == hwnd:
        return True
    try:
        cur = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
        tgt = user32.GetWindowThreadProcessId(hwnd, None)
        if cur != tgt:
            user32.AttachThreadInput(cur, tgt, True)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        if cur != tgt:
            user32.AttachThreadInput(cur, tgt, False)
        if user32.GetForegroundWindow() != hwnd:
            VK_MENU, KEYUP = 0x12, 0x0002
            user32.keybd_event(VK_MENU, 0, 0, 0)
            user32.keybd_event(VK_MENU, 0, KEYUP, 0)
            user32.SetForegroundWindow(hwnd)
        import time
        time.sleep(0.05)               # let focus settle before any paste
        return user32.GetForegroundWindow() == hwnd
    except Exception:
        return False


def window_exe(hwnd: int) -> str:
    """Full path of the program that owns hwnd, or "" if Windows will not say."""
    try:
        user32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
        if not pid.value:
            return ""
        k32.OpenProcess.restype = ctypes.c_void_p
        h = k32.OpenProcess(0x1000, False, pid.value)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = ctypes.c_ulong(len(buf))
            if k32.QueryFullProcessImageNameW(ctypes.c_void_p(h), 0, buf, ctypes.byref(size)):
                return buf.value
            return ""
        finally:
            k32.CloseHandle(ctypes.c_void_p(h))
    except Exception:
        return ""


def window_title(hwnd: int) -> str:
    try:
        buf = ctypes.create_unicode_buffer(512)
        ctypes.windll.user32.GetWindowTextW(ctypes.c_void_p(hwnd), buf, len(buf))
        return buf.value
    except Exception:
        return ""


_icon_cache: dict[str, object] = {}


def exe_icon(path: str):
    """The program's own 32 px icon as a Pillow RGBA image, or None. Cached per
    exe, because the pill asks on every recording start."""
    if not path:
        return None
    if path in _icon_cache:
        return _icon_cache[path]
    img = None
    try:
        img = _extract_icon(path)
    except Exception:
        img = None
    _icon_cache[path] = img
    return img


def _extract_icon(path: str):
    from PIL import Image

    shell32, user32, gdi32 = ctypes.windll.shell32, ctypes.windll.user32, ctypes.windll.gdi32
    large = ctypes.c_void_p()
    if not shell32.ExtractIconExW(path, 0, ctypes.byref(large), None, 1) or not large.value:
        return None
    S = 32

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32),
                    ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
                    ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                    ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
                    ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
                    ("biClrImportant", ctypes.c_uint32)]

    gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
    gdi32.CreateDIBSection.restype = ctypes.c_void_p
    gdi32.SelectObject.restype = ctypes.c_void_p
    hdc = gdi32.CreateCompatibleDC(None)
    bits = ctypes.c_void_p()
    bmi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), S, -S, 1, 32, 0, 0, 0, 0, 0, 0)
    dib = gdi32.CreateDIBSection(ctypes.c_void_p(hdc), ctypes.byref(bmi), 0,
                                 ctypes.byref(bits), None, 0)
    try:
        old = gdi32.SelectObject(ctypes.c_void_p(hdc), ctypes.c_void_p(dib))
        user32.DrawIconEx(ctypes.c_void_p(hdc), 0, 0, large, S, S, 0, None, 3)  # DI_NORMAL
        raw = ctypes.string_at(bits, S * S * 4)
        gdi32.SelectObject(ctypes.c_void_p(hdc), ctypes.c_void_p(old))
    finally:
        gdi32.DeleteObject(ctypes.c_void_p(dib))
        gdi32.DeleteDC(ctypes.c_void_p(hdc))
        user32.DestroyIcon(large)
    img = Image.frombuffer("RGBA", (S, S), raw, "raw", "BGRA", 0, 1).copy()
    if img.getextrema()[3][1] == 0:
        # an old icon with no alpha channel: DrawIconEx left alpha at 0 everywhere,
        # which would draw it fully transparent. Treat it as opaque instead.
        img.putalpha(255)
    return img


_mutex = None


def single_instance() -> bool:
    """True if we are the only Hemsa. The mutex handle must stay referenced."""
    global _mutex
    kernel32 = ctypes.windll.kernel32
    _mutex = kernel32.CreateMutexW(None, False, "Global\\HemsaSingleInstance")
    return kernel32.GetLastError() != 183          # ERROR_ALREADY_EXISTS


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _launch_command() -> str:
    if getattr(sys, "frozen", False):              # PyInstaller exe
        return f'"{sys.executable}"'
    # Not "pythonw.exe -m hemsa" directly: the Run key launches with no particular
    # working directory, and `-m hemsa` needs cwd on the project root to find the
    # package. The batch file's `cd /d` fixes that regardless of how it's invoked.
    bat = Path(__file__).resolve().parents[1] / "Start Hemsa.bat"
    return f'"{bat}"'


def set_autostart(enabled: bool) -> None:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, "Hemsa", 0, winreg.REG_SZ, _launch_command())
        else:
            try:
                winreg.DeleteValue(k, "Hemsa")
            except FileNotFoundError:
                pass


def reconcile_autostart(cfg: dict) -> bool:
    """Put the Run value back when the settings say autostart but Windows disagrees.

    Two ways they drift, and only the first was ever handled: an installer or an
    uninstaller can DELETE the value, and a value can be left pointing at a copy
    of Hemsa that no longer exists (a project folder that moved, an install that
    was removed and replaced). Both look identical from the Settings toggle,
    which goes on saying "on" either way.

    A value pointing at a file that IS there is left alone even when it is not
    this copy: running from source for five minutes must not quietly repoint the
    user's sign-in at the repo. Windows' own Startup Apps UI *disables* an entry
    with a separate flag rather than removing it (see autostart_blocked), so a
    missing or dangling value always means something changed it behind the user's
    back. Never turns autostart ON against a user's OFF. True if it repaired.
    """
    if not cfg.get("autostart"):
        return False
    current = autostart_value()
    if current is not None and _command_target(current).exists():
        return False
    set_autostart(True)
    return True


def _command_target(command: str) -> Path:
    """The file a Run value would execute, without its quotes or arguments."""
    command = command.strip()
    if command.startswith('"'):
        return Path(command[1:].split('"', 1)[0])
    return Path(command.split(" ", 1)[0])


def autostart_value() -> str | None:
    """The command Windows will run for Hemsa at sign-in, or None if there is none."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return winreg.QueryValueEx(k, "Hemsa")[0]
    except OSError:
        return None


def get_autostart() -> bool:
    return autostart_value() is not None


_APPROVED_KEY = (r"Software\Microsoft\Windows\CurrentVersion\Explorer"
                 r"\StartupApproved\Run")


def autostart_blocked() -> bool:
    """True when Windows has DISABLED our Run entry (Task Manager > Startup apps,
    or Settings > Startup). Explorer records that here as a 12-byte blob whose
    first byte is 2 or 3 for disabled and 0 or 6 for enabled; no value at all
    means enabled, which is the normal case. Hemsa must not write this key - it
    is the user's switch, not ours - but it has to READ it, because a toggle that
    says "on" over an entry Windows is ignoring is the exact lie that let
    autostart stay broken unnoticed."""
    data = _read_approved()
    return bool(data) and data[0] in (2, 3)


def _read_approved() -> bytes | None:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _APPROVED_KEY) as k:
            return winreg.QueryValueEx(k, "Hemsa")[0]
    except OSError:
        return None

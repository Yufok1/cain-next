"""On-demand capture of the foreground game or one selected desktop monitor."""
import ctypes
from ctypes import wintypes
from .core import CainError, Window, TITLES, validate_window


def enable_dpi_awareness():
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass


def cursor_position():
    user = ctypes.windll.user32
    user.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user.GetCursorPos.restype = wintypes.BOOL
    point = wintypes.POINT()
    return (point.x, point.y) if user.GetCursorPos(ctypes.byref(point)) else None


def shift_down():
    if not hasattr(ctypes, "windll"):
        return False
    key_state = ctypes.windll.user32.GetAsyncKeyState
    key_state.argtypes = [ctypes.c_int]
    key_state.restype = ctypes.c_short
    return bool(key_state(0x10) & 0x8000)


def remember_pointer(image, rect, before):
    # Pair an ordinary Windows cursor reading with this exact screen grab.
    # Movement during the grab makes the intended point uncertain.
    after = cursor_position()
    image.info.pop("cain_pointer", None)
    if before is not None and before == after:
        x, y = before
        left, top, right, bottom = rect
        if left <= x < right and top <= y < bottom:
            image.info["cain_pointer"] = (x - left, y - top)
    return image


def find_game():
    user = ctypes.windll.user32
    user.FindWindowW.restype = wintypes.HWND
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    user.IsIconic.argtypes = [wintypes.HWND]
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    for title in sorted(TITLES):
        hwnd = user.FindWindowW(None, title)
        if not hwnd or not user.IsWindowVisible(hwnd):
            continue
        rect, origin = wintypes.RECT(), wintypes.POINT()
        if not user.GetClientRect(hwnd, ctypes.byref(rect)):
            continue
        if not user.ClientToScreen(hwnd, ctypes.byref(origin)):
            continue
        return Window(hwnd, title, (origin.x, origin.y, origin.x + rect.right,
                                   origin.y + rect.bottom),
                      user.GetForegroundWindow() == hwnd, bool(user.IsIconic(hwnd)))
    return None


def capture_game(expected=None):
    from PIL import ImageGrab
    before = find_game()
    rect = validate_window(before)
    if expected is not None and before != expected:
        raise CainError("The game window changed. Please try again.")
    pointer = cursor_position()
    comparing = shift_down()
    try:
        image = ImageGrab.grab(bbox=rect, all_screens=True).convert("RGB")
        if comparing and shift_down():
            image.info["cain_compare"] = True
        remember_pointer(image, rect, pointer)
    except Exception as exc:
        raise CainError("I couldn't take a picture of Diablo. Please try again.") from exc
    after = find_game()
    validate_window(after)
    if before != after:
        raise CainError("The game moved while I was looking. Please try again.")
    # Reject blank/near-black exclusive-fullscreen captures instead of asking
    # the model to guess. No desktop fallback and no shrinking tiny text.
    if max(high - low for low, high in image.getextrema()) < 8:
        raise CainError("The picture is blank. Try Diablo's windowed or borderless display.")
    return image


def monitor_rect(point):
    class MonitorInfo(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                    ("work", wintypes.RECT), ("flags", wintypes.DWORD)]

    user = ctypes.windll.user32
    user.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    user.MonitorFromPoint.restype = wintypes.HANDLE
    user.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
    handle = user.MonitorFromPoint(wintypes.POINT(*point), 0)
    info = MonitorInfo()
    info.size = ctypes.sizeof(info)
    if not handle or not user.GetMonitorInfoW(handle, ctypes.byref(info)):
        raise CainError("The display is unavailable.")
    rect = info.monitor
    return rect.left, rect.top, rect.right, rect.bottom


def screen_target(point, *, desktop=True):
    game = find_game()
    if game is not None and game.foreground and not game.minimized:
        validate_window(game)
        return "game", game
    if not desktop:
        raise CainError("Bring Diablo to the front to read it. Desktop capture is off.")
    return "desktop", (point, monitor_rect(point))


def capture_target(target):
    kind, value = target
    if kind == "game":
        return capture_game(value)
    if kind != "desktop":
        raise CainError("Unknown display target.")
    from PIL import ImageGrab
    point, rect = value
    if monitor_rect(point) != rect:
        raise CainError("The display changed. Please try again.")
    pointer = cursor_position()
    try:
        image = ImageGrab.grab(bbox=rect, all_screens=True).convert("RGB")
        return remember_pointer(image, rect, pointer)
    except OSError as exc:
        raise CainError("Windows couldn't capture this display.") from exc

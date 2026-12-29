"""Mouse buttons sent to the foreground window through SendInput, the raw input stream a game reads."""
import ctypes
import time
from ctypes import wintypes

user32 = ctypes.WinDLL('user32', use_last_error=True)

#: dwExtraInfo's type: a pointer-sized integer; a POINTER field makes SendInput refuse every call with error 87.
ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong
INPUT_MOUSE = 0
#: (down, up) MOUSEEVENTF flags per button.
MOUSE_BUTTONS = {'left': (0x0002, 0x0004), 'right': (0x0008, 0x0010), 'middle': (0x0020, 0x0040)}
MOUSEEVENTF_WHEEL = 0x0800
#: mouseData of one notch away from the user and one toward them.
WHEEL_NOTCHES = {'wheel_up': 120, 'wheel_down': -120}


class MOUSEINPUT(ctypes.Structure):
    """Win32 MOUSEINPUT, the largest member of INPUT's union (32 bytes on x64)."""

    _fields_ = (('dx', wintypes.LONG), ('dy', wintypes.LONG), ('mouseData', wintypes.DWORD),
                ('dwFlags', wintypes.DWORD), ('time', wintypes.DWORD), ('dwExtraInfo', ULONG_PTR))


class INPUT(ctypes.Structure):
    """Win32 INPUT holding a mouse event: 40 bytes on x64."""

    _fields_ = (('type', wintypes.DWORD), ('mi', MOUSEINPUT))


def send_mouse(button: str, hold_ms: int = 45) -> None:
    """Press a mouse button, hold it for `hold_ms`, and release it."""
    mouse_button(button, True)
    time.sleep(hold_ms / 1000.0)
    mouse_button(button, False)


def mouse_button(button: str, down: bool) -> None:
    """Presses (`down`) or releases a button."""
    send_event(MOUSE_BUTTONS[button][0 if down else 1])


def turn_wheel(way: str) -> None:
    """Turns the wheel one notch, a WHEEL_NOTCHES name."""
    send_event(MOUSEEVENTF_WHEEL, WHEEL_NOTCHES[way])


def send_event(flags: int, data: int = 0) -> None:
    """Sends one mouse event of MOUSEEVENTF `flags`; OSError when nothing was sent."""
    event = INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, data, flags, 0, 0))
    if user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT)) != 1:
        raise OSError(f'SendInput sent nothing (error {ctypes.get_last_error()})')

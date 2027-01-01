"""What Windows does with a window as a whole: which one is in front, and how it comes up."""
import ctypes
from ctypes import wintypes
from PySide6.QtGui import QGuiApplication
U, K = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32"); U.GetForegroundWindow.restype = wintypes.HWND
U.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]; U.SetForegroundWindow.argtypes = U.IsHungAppWindow.argtypes = U.BringWindowToTop.argtypes = [wintypes.HWND]
STILL, HIDDEN = 3, 13  # DWMWA_TRANSITIONS_FORCEDISABLED, DWMWA_CLOAK

def real(): return QGuiApplication.platformName() == "windows"
def tell(w, what, on):
    if real(): ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(int(w.winId())), what, ctypes.byref(ctypes.c_int(on)), 4)
def still(w, on=True): tell(w, STILL, on)  # it is there, or gone, at once: without growing or fading
def hidden(w, on): tell(w, HIDDEN, on)  # it is open and draws itself, but is not seen

def come(w):
    """In front of the program that is being used. Windows lets only that program do this, so for a moment we count as part of it. Only for what the reader has just asked for: nobody is to be interrupted while typing."""
    w.raise_(); w.activateWindow()
    if not real(): return
    h, there = int(w.winId()), U.GetForegroundWindow()
    if not there or there == h or U.IsHungAppWindow(there): return
    a, b = U.GetWindowThreadProcessId(there, None), K.GetCurrentThreadId(); joined = a != b and U.AttachThreadInput(a, b, True)
    try: U.BringWindowToTop(h); U.SetForegroundWindow(h)
    finally: joined and U.AttachThreadInput(a, b, False)

import sys
import ctypes
from ctypes import wintypes
from cain.app import App

if __name__ == "__main__":
    kernel = ctypes.windll.kernel32
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    mutex = kernel.CreateMutexW(None, False, "Local\\CainNextApplication")
    if kernel.GetLastError() == 183:
        ctypes.windll.user32.MessageBoxW(None, "Cain is already open. Look for the red microphone and draggable light over your screen.", "Cain", 0)
        kernel.CloseHandle(mutex)
        sys.exit(0)
    try:
        App(demo="--demo" in sys.argv).run()
    finally:
        if mutex:
            kernel.CloseHandle(mutex)

"""Global shortcuts owned by a dedicated Win32 message thread. No input injection."""
import ctypes
from ctypes import wintypes
import queue
import threading


class Hotkeys:
    def __init__(self, root, callbacks):
        self.root, self.callbacks = root, callbacks
        self.events = queue.SimpleQueue()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.listen, daemon=True)
        self.thread.start()
        self.dispatch_job = root.after(20, self.dispatch)

    def listen(self):
        user = ctypes.windll.user32
        user.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        user.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                     wintypes.UINT, wintypes.UINT, wintypes.UINT]
        user.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        bindings = [(key, 0x4003, ord(key)) for key in self.callbacks]
        registered = {}
        try:
            for index, (name, modifiers, key) in enumerate(bindings, start=1200):
                if user.RegisterHotKey(None, index, modifiers, key):
                    registered[index] = name
            message = wintypes.MSG()
            while not self.stop.is_set():
                while user.PeekMessageW(ctypes.byref(message), None, 0x312, 0x312, 1):
                    name = registered.get(message.wParam)
                    if name is not None:
                        self.events.put(name)
                self.stop.wait(.012)
        finally:
            for index in registered:
                user.UnregisterHotKey(None, index)

    def dispatch(self):
        while not self.events.empty():
            self.callbacks[self.events.get()]()
        if not self.stop.is_set():
            self.dispatch_job = self.root.after(20, self.dispatch)

    def close(self):
        self.stop.set()
        self.root.after_cancel(self.dispatch_job)
        self.thread.join(timeout=1)

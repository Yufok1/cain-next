"""Global shortcuts owned by a dedicated Win32 message thread. No input injection."""
import ctypes
from ctypes import wintypes
import queue
import threading


class Hotkeys:
    def __init__(self, root, callbacks, talk_down, talk_up, talk_key=""):
        self.root, self.callbacks = root, callbacks
        self.talk_down, self.talk_up = talk_down, talk_up
        self.events = queue.SimpleQueue()
        self.stop = threading.Event()
        self.ready = threading.Event()
        self.missing = []
        self.talk_key = None
        self.preferred_key = talk_key
        self.thread = threading.Thread(target=self.listen, daemon=True)
        self.thread.start()
        self.ready.wait(1)
        self.dispatch_job = root.after(20, self.dispatch)

    def listen(self):
        user = ctypes.windll.user32
        user.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        user.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                     wintypes.UINT, wintypes.UINT, wintypes.UINT]
        user.GetAsyncKeyState.argtypes = [ctypes.c_int]
        user.GetAsyncKeyState.restype = ctypes.c_short
        user.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        bindings = [(key, 0x4003, ord(key)) for key in self.callbacks]
        registered = {}
        pressed = False
        talk_id, talk_vk = 1199, None
        try:
            for index, (name, modifiers, key) in enumerate(bindings, start=1200):
                if user.RegisterHotKey(None, index, modifiers, key):
                    registered[index] = name
                else:
                    self.missing.append(name)
            options = (self.preferred_key,) if self.preferred_key else ("F7", "F8")
            for name in options:
                key = 0x6F + int(name[1:])
                if user.RegisterHotKey(None, talk_id, 0x4000, key):
                    self.talk_key, talk_vk = name, key
                    registered[talk_id] = name
                    break
            if talk_vk is None:
                self.missing.append("talk")
            self.ready.set()
            message = wintypes.MSG()
            while not self.stop.is_set():
                while user.PeekMessageW(ctypes.byref(message), None, 0x312, 0x312, 1):
                    name = registered.get(message.wParam)
                    if message.wParam == talk_id and talk_vk is not None and not pressed:
                        pressed = True
                        self.events.put(("down", None))
                    elif name in self.callbacks:
                        self.events.put(("shortcut", name))
                if pressed and not (user.GetAsyncKeyState(talk_vk) & 0x8000):
                    self.events.put(("up", None))
                    pressed = False
                self.stop.wait(.012)
        finally:
            self.ready.set()
            for index in registered:
                user.UnregisterHotKey(None, index)

    def dispatch(self):
        while not self.events.empty():
            action, value = self.events.get()
            if action == "down":
                self.talk_down()
            elif action == "up":
                self.talk_up()
            else:
                self.callbacks[value]()
        if not self.stop.is_set():
            self.dispatch_job = self.root.after(20, self.dispatch)

    def close(self):
        self.stop.set()
        self.root.after_cancel(self.dispatch_job)
        self.thread.join(timeout=1)

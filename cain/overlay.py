"""Cain's transparent play controls, adapted from the original Cain overlay."""
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import tkinter as tk
from tkinter import font as tkfont

CLEAR = "#010203"
SHADOW = "#05070c"
DIM = "#8590a2"
RECORD = "#f2555a"
GREEN = "#4ade80"
GOLD = "#fbbf24"
BLUE = "#7cc0ff"
WIDTH, HEIGHT = 520, 124
SPOKEN_WIDTH = 245
PROCESSING = {"Starting mic…", "Transcribing…", "Reading…", "Thinking…", "Looking it up"}


class Overlay:
    def __init__(self, app, position):
        self.app = app
        self.root = app.root
        self.position = Path(position)
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.attributes("-transparentcolor", CLEAR)
        self.root.configure(bg=CLEAR)
        self.canvas = tk.Canvas(self.root, bg=CLEAR, width=WIDTH, height=HEIGHT,
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        self.font = tkfont.Font(family="Segoe UI", size=-17, weight="bold")
        self.hint_font = tkfont.Font(family="Segoe UI", size=-13, weight="bold")
        self.idle_hint = self.status = "Click to ask"
        self.lines = []
        self.drag = None
        self.pressed = None
        self.hidden = False
        self.linger = None
        self.capture_result = None
        self.capture_result_job = None
        self.spinner_job = None
        self.spinner_angle = 90
        self.menu = tk.Menu(self.root, tearoff=False)
        self.menu.add_command(label="Read", command=lambda: app.begin("read"))
        self.menu.add_command(label="Choose reading area…", command=lambda: app.begin("read", select=True))
        self.menu.add_command(label="Type a question…", command=app.type_question)
        self.menu.add_command(label="Last answer…", command=self.show_answer)
        self.menu.add_separator()
        self.menu.add_command(label="Settings…", command=app.settings)
        self.menu.add_command(label="Quit Cain", command=app.close)
        x, y = (self.root.winfo_screenwidth() - WIDTH) // 2, 48
        try:
            saved = json.loads(self.position.read_text(encoding="utf-8"))
            sx, sy = int(saved[0]), int(saved[1])
            # Test the actual handle so a disconnected monitor cannot strand Cain.
            point = wintypes.POINT(sx + 28, sy + 90)
            monitor = ctypes.windll.user32.MonitorFromPoint
            monitor.argtypes = [wintypes.POINT, wintypes.DWORD]
            monitor.restype = wintypes.HANDLE
            if monitor(point, 0):
                x, y = sx, sy
        except (OSError, ValueError, TypeError, IndexError, KeyError):
            pass
        self.root.geometry(f"{WIDTH}x{HEIGHT}+{x}+{y}")
        self.root.update_idletasks()
        user = ctypes.windll.user32
        user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user.GetAncestor.restype = wintypes.HWND
        hwnd = user.GetAncestor(self.root.winfo_id(), 2)
        user.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
        # A click on our controls must leave keyboard focus in the game.
        style = user.GetWindowLongW(hwnd, -20)
        user.SetWindowLongW(hwnd, -20, style | 0x08000000)
        self.root.deiconify()
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.move)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Motion>", self.hover)
        self.draw()

    def label(self, x, y, text, color, font, anchor="center", tag="hint"):
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (2, 2)):
            self.canvas.create_text(x + dx, y + dy, text=text, fill=SHADOW,
                                    font=font, anchor=anchor, tags=tag)
        self.canvas.create_text(x, y, text=text, fill=color, font=font, anchor=anchor, tags=tag)

    def draw(self):
        c, app = self.canvas, self.app
        c.delete("all")
        spinning = not self.hidden and app.busy and self.status in PROCESSING
        if not spinning and self.spinner_job is not None:
            self.root.after_cancel(self.spinner_job)
            self.spinner_job = None
        if self.hidden:
            return
        # Keep the controls and draggable status light in their usual positions.
        for name, x, radius in (("close", 28, 10), ("gear", 52, 10), ("mic", 84, 17)):
            c.create_oval(x-radius, 44-radius, x+radius, 44+radius, fill="#161c26",
                          outline=RECORD if name == "mic" else SHADOW, width=2, tags=name)
        c.create_line(24, 40, 32, 48, fill=DIM, width=2, tags="close")
        c.create_line(32, 40, 24, 48, fill=DIM, width=2, tags="close")
        c.create_text(52, 44, text="⚙", font=("Segoe UI Symbol", -18), fill=DIM, tags="gear")
        if app.busy and not app.recording:
            c.create_rectangle(78, 38, 90, 50, fill=RECORD, outline="", tags="mic")
        else:
            mic_color = GREEN if app.recording else RECORD
            c.create_oval(80, 35, 88, 46, fill=mic_color, outline="", tags="mic")
            c.create_arc(76, 37, 92, 52, start=200, extent=140, style="arc",
                         outline=mic_color, width=2, tags="mic")
            c.create_line(84, 51, 84, 55, fill=mic_color, width=2, tags="mic")
        if app.recording:
            c.create_oval(105, 27, 139, 61, fill="#161c26", outline=RECORD, width=2, tags="stop")
            c.create_text(122, 44, text="×", fill=RECORD, font=self.font, tags="stop")
        color = GREEN if app.recording else GOLD if app.busy else DIM
        if self.status == "Speaking":
            color = BLUE
        elif self.status == "Try again":
            color = RECORD
        c.create_oval(8, 70, 48, 110, fill="#141a23", outline=DIM, tags="drag")
        if spinning:
            c.create_oval(15, 77, 41, 103, outline="#635330", width=4, tags="drag")
            c.create_arc(15, 77, 41, 103, start=self.spinner_angle, extent=105,
                         style="arc", outline=GOLD, width=4, tags=("drag", "spinner"))
            if self.spinner_job is None:
                self.spinner_job = self.root.after(45, self.spin)
        else:
            c.create_oval(17, 79, 39, 101, fill=color, outline=SHADOW, tags="drag")
        for points in ((28,64,24,70,32,70),(28,116,24,110,32,110),
                       (2,90,8,86,8,94),(54,90,48,86,48,94)):
            c.create_polygon(*points, fill=DIM, outline=SHADOW, tags="drag")
        if self.capture_result is True:
            c.create_oval(56, 78, 80, 102, fill="#141a23", outline=GREEN, width=2, tags="capture_ok")
            c.create_line(62, 90, 66, 94, 74, 85, fill=GREEN, width=3, tags="capture_ok")
        elif self.capture_result is False:
            self.label(59, 90, "Screen missed", "#ff9396", self.hint_font,
                       anchor="w", tag="capture_missed")
        for row, line in enumerate(self.lines):
            self.label(153, 34 + 21 * row, line, "#eef2f7", self.hint_font, anchor="w", tag="spoken")

    def set_status(self, value):
        self.status = value
        self.draw()

    def spin(self):
        self.spinner_angle = (self.spinner_angle - 18) % 360
        self.canvas.itemconfigure("spinner", start=self.spinner_angle)
        self.spinner_job = self.root.after(45, self.spin)

    def capture_feedback(self, succeeded):
        self.clear_capture_feedback()
        self.capture_result = succeeded
        self.capture_result_job = self.root.after(1200 if succeeded else 2400, self.end_capture_feedback)
        self.draw()

    def clear_capture_feedback(self):
        if self.capture_result_job is not None:
            self.root.after_cancel(self.capture_result_job)
            self.capture_result_job = None
        self.capture_result = None

    def end_capture_feedback(self):
        self.capture_result_job = None
        self.capture_result = None
        self.draw()

    def clear_spoken(self):
        if self.linger is not None:
            self.root.after_cancel(self.linger)
            self.linger = None
        self.lines.clear()
        self.draw()

    def add_spoken(self, text):
        # Keep the two latest lines of the actual utterance.
        for word in text.split():
            self.append_word(word)
        self.draw()

    def append_word(self, word):
        line = f"{self.lines[-1]} {word}" if self.lines else word
        if self.lines and self.hint_font.measure(line) <= SPOKEN_WIDTH:
            self.lines[-1] = line
        else:
            while self.hint_font.measure(word) > SPOKEN_WIDTH:
                end = next(i for i in range(1, len(word) + 1)
                           if self.hint_font.measure(word[:i]) > SPOKEN_WIDTH)
                self.lines.append(word[:end - 1])
                word = word[end - 1:]
            self.lines.append(word)
            self.lines = self.lines[-2:]

    def fade_later(self, delay=650):
        if self.linger is not None:
            self.root.after_cancel(self.linger)
        self.linger = self.root.after(delay, self.clear_spoken)

    def hit(self):
        tags = self.canvas.gettags("current")
        return tags[0] if tags else ""

    def hover(self, event):
        name = self.hit()
        self.canvas.configure(cursor="fleur" if name == "drag" else
                              "hand2" if name in ("mic", "gear", "close", "stop") else "")

    def press(self, event):
        self.pressed = self.hit()
        if self.pressed == "drag":
            self.drag = event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y()

    def move(self, event):
        if self.drag:
            self.root.geometry(f"+{event.x_root-self.drag[0]}+{event.y_root-self.drag[1]}")

    def release(self, event):
        pressed, self.pressed = self.pressed, None
        if self.drag:
            self.drag = None
            if not self.app.demo:
                try:
                    self.position.parent.mkdir(parents=True, exist_ok=True)
                    self.position.write_text(json.dumps([self.root.winfo_x(), self.root.winfo_y()]), encoding="utf-8")
                except OSError:
                    pass
        elif pressed == self.hit():
            if pressed == "gear":
                # Grey out what can't run during a request instead of ignoring the click.
                idle = "disabled" if self.app.busy else "normal"
                for label in ("Read", "Choose reading area…", "Type a question…", "Settings…"):
                    self.menu.entryconfigure(label, state=idle)
                saved = self.app.last or self.app.last_error
                self.menu.entryconfigure("Last answer…", state=idle if saved else "disabled")
                try:
                    self.menu.tk_popup(event.x_root, event.y_root)
                finally:
                    self.menu.grab_release()
            elif pressed == "mic":
                if self.app.busy and not self.app.recording:
                    self.app.stop()
                else:
                    self.app.ask()
            elif pressed == "stop":
                self.app.stop()
            elif pressed == "close":
                self.app.close()

    def show_answer(self):
        if self.app.busy or not (self.app.last or self.app.last_error):
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Cain · Last answer")
        dialog.attributes("-topmost", True)
        from tkinter.scrolledtext import ScrolledText
        words = ScrolledText(dialog, wrap="word", width=42, height=12, padx=12, pady=10,
                             font=("Segoe UI", 13))
        words.pack(fill="both", expand=True)
        sources = "\n\nSources\n" + "\n".join(self.app.last_sources) if self.app.last_sources else ""
        text = self.app.last + sources
        if self.app.last_error:
            text = "Last problem\n" + self.app.last_error + ("\n\nLast answer\n" + text if self.app.last else "")
        words.insert("1.0", text)
        words.configure(state="disabled")

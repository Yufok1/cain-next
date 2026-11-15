"""Draw a temporary click-through cue over a verified screenshot region."""
import ctypes
from ctypes import wintypes
import re
import time
import tkinter as tk
from dataclasses import dataclass

from PIL import Image, ImageChops, ImageGrab, ImageStat, ImageTk

from .capture import find_game, monitor_rect
from .core import CainError
from .overlay import CLEAR
from .answers import Answer, Mark

INK = "#131121"
AQUA = "#41efdf"
CORAL = "#ff747b"
VIOLET = "#bc9aff"


def foreground():
    lookup = ctypes.windll.user32.GetForegroundWindow
    lookup.restype = wintypes.HWND
    return lookup()


def target_rect(target, focus):
    if not focus or foreground() != focus:
        return None
    kind, info = target
    if kind == "game":
        return info.rect if find_game() == info else None
    point, rect = info
    return rect if monitor_rect(point) == rect else None


def crop_box(box, size, pad):
    x1, y1, x2, y2 = box
    return max(0, x1-pad), max(0, y1-pad), min(size[0], x2+pad), min(size[1], y2+pad)


def unchanged(reference, now):
    if reference.size != now.size:
        return False
    before, after = reference.convert("RGB"), now.convert("RGB")
    difference = ImageChops.difference(before, after)
    signed = ImageChops.subtract(before, after, offset=128)
    center = tuple(ImageStat.Stat(signed).median)
    # Ignore mild, nearly uniform compositor brightness shifts. Color
    # changes and changes to the shape of letters still count.
    if max(abs(n-128) for n in center) <= 35 and max(center)-min(center) < 7:
        difference = ImageChops.difference(signed, Image.new("RGB", signed.size, center))
    diff = difference.convert("L")
    return sum(diff.histogram()[24:]) < diff.width * diff.height * .045


def zoom_layout(box, image_size, crop_size):
    left, top, right, bottom = box
    width, height = image_size
    cw, ch = crop_size
    margin, gap = 8, 12
    # Leave a gap between the inset and the pixels used to check the target.
    available = {
        "right": (width-right-margin-gap, height-2*margin),
        "left": (left-margin-gap, height-2*margin),
        "below": (width-2*margin, height-bottom-margin-gap),
        "above": (width-2*margin, top-margin-gap),
    }
    scales = {side: min(2.5, 328/cw, 206/ch, w/cw, h/ch)
              for side, (w, h) in available.items()}
    side = max(scales, key=scales.get)
    scale = scales[side]
    w, h = round(cw*scale), round(ch*scale)
    # Keep the magnified detail beside its source, including on large monitors.
    x = max(margin, min(width-margin-w, (left+right-w)//2))
    y = max(margin, min(height-margin-h, (top+bottom-h)//2))
    if side in ("left", "right"):
        x = left-gap-w if side == "left" else right+gap
    else:
        y = top-gap-h if side == "above" else bottom+gap
    return scale, x, y


@dataclass(frozen=True)
class RecentCue:
    mark: Mark
    target_kind: str
    rect: tuple
    focus: int
    patch: Image.Image

    def followup(self, question, image, anchor):
        if image is None or not anchor:
            return None
        words = " ".join(re.findall(r"[a-z]+", question.casefold().replace("’", "").replace("'", "")))
        words = re.sub(r"^(?:hey )?cain ", "", words)
        words = re.sub(r"^(?:(?:can|could|would) you |please )+", "", words)
        words = re.sub(r"(?: please| again)+$", "", words)
        closer = re.fullmatch(r"(?:i (?:still )?(?:cant|cannot|dont) (?:see|find) (?:it|that)|"
                              r"zoom in(?: on (?:it|that)| a (?:bit|little))?|"
                              r"(?:show me |a little )?closer|give me a closer look)", words)
        if not closer and not re.fullmatch(r"(?:where(?: exactly)?(?: is|s) (?:it|that)|where(?: exactly)?|"
                                           r"which one(?: is it)?|show me|point (?:it out|to it))", words):
            return None
        target, focus = anchor
        kind, value = target
        rect = value.rect if kind == "game" else value[1]
        if (kind, rect, focus) != (self.target_kind, self.rect, self.focus):
            return None
        if image.size != (rect[2] - rect[0], rect[3] - rect[1]):
            return None
        box = self.mark.pixels(image.size)
        if not unchanged(self.patch, image.crop(crop_box(box, image.size, 8))):
            return None
        x = min(2, 3 * (box[0] + box[2]) // (2 * image.width))
        y = min(2, 3 * (box[1] + box[3]) // (2 * image.height))
        place = (("upper left", "top center", "upper right"),
                 ("middle left", "center", "middle right"),
                 ("lower left", "bottom center", "lower right"))[y][x]
        mark = Mark("zoom", self.mark.bounds, self.mark.label) if closer else self.mark
        name = mark.label.rstrip(".!?") if mark.label else "The target"
        return Answer(f"{name} is near the {place} of the screen.", mark)


def arrow_path(box, size, inset=None):
    """Bend a short stroke toward the target from the side with most room."""
    x1, y1, x2, y2 = box
    w, h = size
    mx, my = (x1+x2)/2, (y1+y2)/2
    limits = [0, w, 0, h]
    if inset:
        l, t, r, b = inset
        if r <= x1:
            limits[0] = r
        elif l >= x2:
            limits[1] = l
        if b <= y1:
            limits[2] = b
        elif t >= y2:
            limits[3] = t
    room, x, y, dx, dy = max(((x1-limits[0], x1, my, -1, 0), (limits[1]-x2, x2, my, 1, 0),
                              (y1-limits[2], mx, y1, 0, -1), (limits[3]-y2, mx, y2, 0, 1)), key=lambda edge: edge[0])
    length = min(112, room-20, max(46, min(w, h)*.14))
    if length < 20:
        return []
    tip_x, tip_y = x + dx*11, y + dy*11
    points = []
    for step in range(15):
        t = step/14
        distance = length * (1-t)
        bend = length * (1-t) * (t-.25)
        points.append((min(w-4, max(4, tip_x + dx*distance - dy*bend)),
                       min(h-4, max(4, tip_y + dy*distance + dx*bend))))
    return points


class VisualGuide:
    def __init__(self, root):
        self.root = root
        self.window = self.job = self.photo = None
        self.stroke_job = None

    def clear(self):
        if self.stroke_job is not None:
            self.root.after_cancel(self.stroke_job)
            self.stroke_job = None
        if self.job is not None:
            self.root.after_cancel(self.job)
            self.job = None
        if self.window is not None:
            self.window.destroy()
            self.window = self.photo = None

    def show(self, mark, image, target, focus):
        self.clear()
        try:
            rect = target_rect(target, focus)
            if rect is None or (rect[2]-rect[0], rect[3]-rect[1]) != image.size:
                return False
            box = mark.pixels(image.size)
            if box[2]-box[0] < 5 or box[3]-box[1] < 5:
                return False
            left, top, right, bottom = box
            mx = max(1, (right-left) // 8)
            my = max(1, (bottom-top) // 4)
            sample_box = left+mx, top+my, right-mx, bottom-my
            reference = image.crop(sample_box)
            sx, sy, ex, ey = sample_box
            x, y = rect[:2]
            sample_screen = (x+sx, y+sy, x+ex, y+ey)
            current = ImageGrab.grab(bbox=sample_screen, all_screens=True)
            if not unchanged(reference, current):
                return False
            reference = current
            if target_rect(target, focus) != rect:
                return False
            self.draw(mark.kind, image, box, rect)
        except (OSError, tk.TclError, CainError):
            self.clear()
            return False

        started = time.monotonic()

        def tick():
            self.job = None
            elapsed = time.monotonic() - started
            try:
                if elapsed >= 5 or target_rect(target, focus) != rect:
                    self.clear()
                    return
                if not unchanged(reference, ImageGrab.grab(bbox=sample_screen, all_screens=True)):
                    self.clear()
                    return
                if elapsed > 3.5:
                    self.window.attributes("-alpha", max(.02, (5 - elapsed) / 1.5))
                self.job = self.root.after(160, tick)
            except (OSError, tk.TclError, CainError):
                self.clear()

        self.job = self.root.after(160, tick)
        return True

    def draw(self, kind, image, box, rect):
        window = self.window = tk.Toplevel(self.root)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        window.attributes("-transparentcolor", CLEAR)
        canvas = tk.Canvas(window, width=image.width, height=image.height, bg=CLEAR,
                           bd=0, highlightthickness=0)
        canvas.pack()
        left, top, right, bottom = box
        tint = VIOLET if kind == "zoom" else AQUA
        if kind == "underline":
            line_y = bottom + 5 if bottom + 8 < image.height else max(2, top-5)
            for color, width in ((INK, 7), (AQUA, 3)):
                canvas.create_line(left, line_y, right, line_y, fill=color, width=width, capstyle="round")
        else:
            # Four rounded chalk corners leave the item, label, or map tile clear.
            l, t, r, b = crop_box(box, image.size, 7)
            arm = min(18, (r-l)/3, (b-t)/3)
            for x, y, sx, sy in ((l,t,1,1),(r,t,-1,1),(r,b,-1,-1),(l,b,1,-1)):
                for color, width in ((INK, 7), (tint, 3)):
                    canvas.create_line(x+sx*arm,y, x,y, x,y+sy*arm, fill=color, width=width,
                                       smooth=True, capstyle="round")

        inset_box = None
        if kind == "zoom":
            crop = image.crop(crop_box(box, image.size, 6))
            scale, ix, iy = zoom_layout(box, image.size, crop.size)
            if scale > 1.12:
                inset = crop.resize((round(crop.width*scale), round(crop.height*scale)),
                                    Image.Resampling.LANCZOS)
                self.photo = ImageTk.PhotoImage(inset, master=self.root)
                inset_box = (ix-2, iy-2, ix+inset.width+2, iy+inset.height+2)
                canvas.create_rectangle(*inset_box, fill=tint, outline=INK, width=2)
                canvas.create_image(ix, iy, image=self.photo, anchor="nw")

        points = arrow_path(box, image.size, inset_box)
        if points:
            shadow, stroke = [canvas.create_line(*points[0], *points[1], fill=color, width=width,
                                                 capstyle="round", joinstyle="round")
                              for color, width in ((INK, 8), (CORAL, 4))]

            def trace(count):
                self.stroke_job = None
                coords = [value for point in points[:count] for value in point]
                for line in (shadow, stroke):
                    canvas.coords(line, *coords)
                if count < len(points):
                    self.stroke_job = self.root.after(32, trace, min(count+2, len(points)))
                else:
                    for line, shape in ((shadow, (14, 18, 8)), (stroke, (12, 15, 6))):
                        canvas.itemconfigure(line, arrow="last", arrowshape=shape)
            trace(2)

        # Tk's geometry string interprets negatives relative to the right edge.
        # Explicit signed screen coordinates also support left-of-primary monitors.
        window.geometry(f"{image.width}x{image.height}")
        window.update_idletasks()
        user = ctypes.windll.user32
        user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user.GetAncestor.restype = wintypes.HWND
        user.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user.GetWindowLongW.restype = wintypes.LONG
        user.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
        user.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, ctypes.c_int, wintypes.UINT]
        hwnd = user.GetAncestor(window.winfo_id(), 2)
        style = user.GetWindowLongW(hwnd, -20)
        user.SetWindowLongW(hwnd, -20, style | 0x08000000 | 0x20 | 0x80)
        window.deiconify()
        if not user.SetWindowPos(hwnd, ctypes.c_void_p(-1), rect[0], rect[1],
                                 image.width, image.height, 0x10):
            raise OSError("Could not position the visual guide")

"""Windows input-device selection, shared by Settings and the recording helper."""
import math
import tkinter as tk
from tkinter import ttk

DEFAULT = "Windows default"


def input_devices(sd):
    hosts = sd.query_hostapis()
    devices = {}
    for index, device in enumerate(sd.query_devices()):
        if device["max_input_channels"] > 0:
            name = f"{device['name']} ({hosts[device['hostapi']]['name']})"
            devices.setdefault(name, index)
    return devices


def input_index(sd, name):
    if not name:
        return None
    devices = input_devices(sd)
    if name not in devices:
        raise ValueError("Selected microphone disconnected")
    return devices[name]


def recording_inputs(sd, preferred):
    """Prefer the chosen and default mics, then distinct physical inputs."""
    hosts = sd.query_hostapis()
    default = sd.default.device[0]
    candidates = []
    for index, device in enumerate(sd.query_devices()):
        name = device["name"].strip()
        label = f"{name} ({hosts[device['hostapi']]['name']})"
        if device["max_input_channels"] <= 0 or not device["default_samplerate"]:
            continue
        if any(alias in name.casefold() for alias in (
                "sound mapper", "primary sound capture", "stereo mix", "loopback", "what u hear")):
            continue
        candidates.append((label != preferred, index != default, index, name.casefold(),
                           label, int(device["default_samplerate"])))
    for _, _, index, key, label, rate in sorted(candidates):
        yield index, label, rate, key


def choose_microphone(parent, selected, save):
    """Show a local level meter. Release the device before returning to gameplay."""
    from tkinter import messagebox
    try:
        import sounddevice as sd
        import numpy as np
        devices = input_devices(sd)
    except Exception:
        messagebox.showerror("Cain microphone", "Windows could not list the microphones. Connect one and try again.", parent=parent)
        return

    window = tk.Toplevel(parent)
    window.title("Cain microphone")
    window.attributes("-topmost", True)
    window.transient(parent)
    window.grab_set()
    choice = tk.StringVar(value=selected or DEFAULT)
    selector = ttk.Combobox(window, state="readonly", textvariable=choice,
                            width=46, values=[DEFAULT, *devices])
    selector.pack(fill="x", padx=16, pady=(16, 8))
    hint = tk.StringVar()
    ttk.Label(window, textvariable=hint, wraplength=390).pack(anchor="w", padx=16)
    meter = ttk.Progressbar(window, maximum=60, length=330)
    meter.pack(fill="x", padx=16, pady=10)
    stream = None
    meter_job = None
    level = 0.0

    def close_stream():
        nonlocal stream
        if stream is not None:
            stream.close()
            stream = None

    def callback(data, *_):
        nonlocal level
        level = float(np.max(np.abs(data)))

    def listen(event=None):
        nonlocal stream, level
        close_stream()
        level = 0.0
        try:
            name = choice.get()
            index = None if name == DEFAULT else devices[name]
            stream = sd.InputStream(device=index, channels=1, samplerate=16000,
                                    blocksize=480, dtype="float32", callback=callback)
            stream.start()
            hint.set("Speak into your microphone. The bar should move.")
            use.configure(state="normal")
        except Exception:
            close_stream()
            hint.set("That input is unavailable. Try another microphone or check Windows microphone access.")
            use.configure(state="disabled")

    def tick():
        nonlocal meter_job
        meter["value"] = max(0, 60 + 20 * math.log10(max(0.001, level)))
        meter_job = window.after(80, tick)

    def apply():
        save("" if choice.get() == DEFAULT else choice.get())
        window.destroy()

    use = ttk.Button(window, text="Use this microphone", command=apply)
    use.pack(padx=16, pady=(0, 12))

    def cleanup(event):
        if event.widget is window:
            if meter_job:
                window.after_cancel(meter_job)
            close_stream()

    window.bind("<Destroy>", cleanup)
    selector.bind("<<ComboboxSelected>>", listen)
    listen()
    tick()

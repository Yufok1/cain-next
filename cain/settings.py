"""The optional desktop settings window. Gameplay stays in the compact overlay."""
from dataclasses import replace
import threading
import tkinter as tk
from tkinter import ttk

from .core import CainError
from .microphone import choose_microphone
from .preferences import EFFORTS, PAUSES, TALK_KEYS, codex_catalog, model_slug
from .speech import Speaker

DEFAULT_MODEL = "Codex default"
EFFORT_LABELS = {"": "Model default", "none": "None", "minimal": "Minimal",
                 "low": "Low", "medium": "Medium", "high": "High", "xhigh": "Extra high",
                 "max": "Max", "ultra": "Ultra"}
AUTOMATIC = "Automatic"


def show_settings(app):
    saved = app.preferences
    dialog = tk.Toplevel(app.root)
    dialog.title("Cain settings")
    dialog.transient(app.root)
    dialog.minsize(448, 358)
    dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)

    frame = ttk.Frame(dialog, padding=14)
    frame.pack(fill="both", expand=True)
    tabs = ttk.Notebook(frame)
    tabs.pack(fill="both", expand=True)
    tabs.enable_traversal()

    def page(name):
        panel = ttk.Frame(tabs, padding=14)
        tabs.add(panel, text=name)
        panel.columnconfigure(1, weight=1)
        return panel

    def field(panel, row, title, variable, options, editable=False, name=None):
        ttk.Label(panel, text=title).grid(row=row, column=0, sticky="w", pady=5, padx=(0, 14))
        box = ttk.Combobox(panel, textvariable=variable, values=options,
                           state="normal" if editable else "readonly", name=name)
        box.grid(row=row, column=1, sticky="ew", pady=5)
        return box

    def note(panel, row, text=None, variable=None):
        ttk.Label(panel, text=text, textvariable=variable, wraplength=402,
                  justify="left").grid(row=row, column=0, columnspan=2, sticky="w", pady=(2, 6))

    answers = page("Answers")
    catalog = codex_catalog()
    model = tk.StringVar(value=saved.codex_model or DEFAULT_MODEL)
    known = tuple(dict.fromkeys((DEFAULT_MODEL, *catalog, *([saved.codex_model] if saved.codex_model else []))))
    field(answers, 0, "Codex model", model, known, editable=True, name="codex_model")
    effort = tk.StringVar(value=EFFORT_LABELS[saved.reasoning_effort])
    effort_box = field(answers, 1, "Thinking level", effort, (), name="thinking")
    note(answers, 2, "Low is quickest for play. Higher levels can take longer.")
    ttk.Label(answers, text="Character, mode and goal (optional)").grid(row=3, column=0,
                                                                      columnspan=2, sticky="w", pady=(8, 3))
    profile = tk.Text(answers, name="game_profile", width=43, height=3, wrap="word", font=("Segoe UI", 10),
                      padx=6, pady=5, relief="solid", borderwidth=1)
    profile.grid(row=4, column=0, columnspan=2, sticky="nsew")
    profile.insert("1.0", saved.game_profile)
    answers.rowconfigure(4, weight=1)
    note(answers, 5, "Example: Paladin, offline, Nightmare. Help me improve resistances.")
    if saved.character:
        note(answers, 7, "Saved character: " + ", ".join(f"{key.replace('_', ' ')} {value}" for key, value in saved.character.items())
             + ". Say 'forget my character' to clear it.")
    ttk.Button(answers, text="Clear session", command=app.reset_session).grid(row=6, column=0, sticky="w", pady=3)

    def update_efforts(*_):
        choices = ("", *catalog.get(model.get().strip(), EFFORTS))
        labels = [EFFORT_LABELS[level] for level in choices]
        effort_box.configure(values=labels)
        if effort.get() not in labels:
            effort.set(EFFORT_LABELS[""])

    model.trace_add("write", update_efforts)
    update_efforts()

    voice_tab = page("Voice")
    note(voice_tab, 0, "Cain uses the installed Windows voice.")
    rate = tk.IntVar(value=saved.voice_rate)
    ttk.Label(voice_tab, text="Speaking pace").grid(row=1, column=0, sticky="w", padx=(0, 14))
    ttk.Scale(voice_tab, variable=rate, from_=-5, to=5).grid(row=1, column=1, sticky="ew", pady=(8, 1))
    pace_labels = ttk.Frame(voice_tab)
    pace_labels.grid(row=2, column=1, sticky="ew")
    ttk.Label(pace_labels, text="Slower").pack(side="left")
    ttk.Label(pace_labels, text="Faster").pack(side="right")
    mic = tk.StringVar(value=saved.microphone)
    mic_label = tk.StringVar()

    def mic_display(*_):
        mic_label.set(mic.get() or "Automatic (Windows input first)")

    mic.trace_add("write", mic_display)
    mic_display()
    ttk.Label(voice_tab, text="Microphone").grid(row=3, column=0, sticky="w", pady=(12, 0))
    ttk.Label(voice_tab, textvariable=mic_label, wraplength=255).grid(row=3, column=1, sticky="w", pady=(12, 0))
    ttk.Button(voice_tab, text="Choose or test microphone",
               command=lambda: choose_microphone(dialog, mic.get(), mic.set)).grid(row=4, column=1, sticky="w", pady=6)

    preview = Speaker()
    preview_cancel = None

    def preview_voice():
        nonlocal preview_cancel
        if preview_cancel:
            preview_cancel.set()
            preview.stop()
        cancel = preview_cancel = threading.Event()
        speed = rate.get()

        def play():
            try:
                preview.speak("What would you like to know?", cancel, speed)
            except (OSError, RuntimeError):
                pass

        threading.Thread(target=play, daemon=True).start()

    ttk.Button(voice_tab, text="Preview voice", command=preview_voice).grid(row=5, column=1, sticky="w")

    controls = page("Controls")
    key = tk.StringVar(value=saved.talk_key or AUTOMATIC)
    field(controls, 0, "Push-to-talk key", key, (AUTOMATIC, *TALK_KEYS), name="talk_key")
    active_key = app.shortcuts.talk_key if app.shortcuts else "F7"
    note(controls, 1, f"Active key: {active_key}. Hold to talk and release to send." if active_key
         else "No push-to-talk key is available. Choose another key here.")
    pause = tk.StringVar(value=f"{saved.silence_seconds:g}")
    field(controls, 2, "Mic button pause", pause, [f"{value:g}" for value in PAUSES], name="silence_seconds")
    note(controls, 3, "Seconds of quiet before a mic-button question sends.")
    desktop = tk.BooleanVar(value=saved.desktop_capture)
    spoken = tk.BooleanVar(value=saved.spoken_words)
    ttk.Checkbutton(controls, text="Let Cain capture the desktop outside Diablo", variable=desktop).grid(
        row=4, column=0, columnspan=2, sticky="w", pady=(6, 3))
    note(controls, 5, "Captured images are sent to Codex. With this off, you can still ask without an image.")
    ttk.Checkbutton(controls, text="Show answer words as spoken", variable=spoken).grid(
        row=6, column=0, columnspan=2, sticky="w", pady=3)

    footer = ttk.Frame(frame)
    footer.pack(fill="x", pady=(12, 0))
    error = tk.StringVar()
    ttk.Label(frame, textvariable=error, wraplength=408).pack(anchor="w", pady=(5, 0))

    def save():
        model_value = model.get().strip()
        if model_value == DEFAULT_MODEL:
            model_value = ""
        if model_value and not model_slug(model_value):
            error.set("Enter a Codex model ID, or choose Codex default.")
            tabs.select(answers)
            return
        level = next(value for value, label in EFFORT_LABELS.items() if label == effort.get())
        try:
            app.update_preferences(replace(saved, codex_model=model_value, reasoning_effort=level,
                                           game_profile=profile.get("1.0", "end").strip()[:1200],
                                           voice_rate=rate.get(), microphone=mic.get(),
                                           silence_seconds=float(pause.get()), spoken_words=spoken.get(),
                                           desktop_capture=desktop.get(), talk_key="" if key.get() == AUTOMATIC else key.get()))
        except OSError:
            error.set("Cain could not save your preferences. Check the folder and try again.")
            return
        except CainError as exc:
            error.set(str(exc))
            tabs.select(controls)
            return
        dialog.destroy()

    def account():
        try:
            app.account()
        except OSError:
            error.set("Cain could not open account settings.")
            return
        dialog.destroy()

    def close_preview(event):
        if event.widget is dialog and preview_cancel:
            preview_cancel.set()
            preview.stop()

    ttk.Button(footer, text="Account", command=account).pack(side="left")
    ttk.Button(footer, name="save", text="Save changes", command=save).pack(side="right")
    ttk.Button(footer, text="Cancel", command=dialog.destroy).pack(side="right", padx=8)
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    dialog.bind("<Destroy>", close_preview)
    return dialog

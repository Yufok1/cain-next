"""The optional desktop settings window. Gameplay stays in the compact overlay."""
from dataclasses import replace
import queue
import threading
import tkinter as tk
from tkinter import ttk

from .agy import agy_catalog
from .core import CainError, Cancelled
from .microphone import choose_microphone
from .preferences import EFFORTS, PAUSES, codex_catalog, model_slug
from .speech import Speaker

DEFAULT_MODEL = "Codex default"
AGY_DEFAULT = "Antigravity default"
AGY_EFFORT_DEFAULT = "Provider default"
AGY = "Antigravity (AGY)"
EFFORT_LABELS = {"": "Model default", "none": "None", "minimal": "Minimal",
                 "low": "Low", "medium": "Medium", "high": "High", "xhigh": "Extra high",
                 "max": "Max", "ultra": "Ultra"}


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
    provider = tk.StringVar(value="Codex" if saved.provider == "codex" else AGY)
    field(answers, 0, "AI provider", provider, (AGY, "Codex"), name="provider")
    codex_section = ttk.Frame(answers, name="codex_settings")
    agy_section = ttk.Frame(answers, name="agy_settings")
    for section in (codex_section, agy_section):
        section.columnconfigure(1, weight=1)
    catalog = None
    model = tk.StringVar(value=saved.codex_model or DEFAULT_MODEL)
    codex_model = field(codex_section, 0, "Codex model", model, (DEFAULT_MODEL,),
                        editable=True, name="codex_model")
    effort = tk.StringVar(value=EFFORT_LABELS[saved.reasoning_effort])
    effort_box = field(codex_section, 1, "Thinking level", effort, (), name="thinking")
    note(codex_section, 2, "Low is quickest for play. Higher levels can take longer.")

    agy_choices = {AGY_DEFAULT: ""}
    if saved.agy_model:
        agy_choices[saved.agy_model] = saved.agy_model
    agy_selection = tk.StringVar(value=saved.agy_model or AGY_DEFAULT)
    agy_model = field(agy_section, 0, "AGY model", agy_selection, tuple(agy_choices), name="agy_model")
    agy_effort_choices = {AGY_EFFORT_DEFAULT: ""}
    if saved.agy_effort:
        agy_effort_choices[EFFORT_LABELS.get(saved.agy_effort, saved.agy_effort)] = saved.agy_effort
    agy_effort = tk.StringVar(value=EFFORT_LABELS.get(saved.agy_effort, saved.agy_effort)
                             if saved.agy_effort else AGY_EFFORT_DEFAULT)
    agy_effort_box = field(agy_section, 1, "AGY thinking", agy_effort,
                           tuple(agy_effort_choices), name="agy_thinking")
    agy_status = tk.StringVar()
    note(agy_section, 2, variable=agy_status)
    model_events = queue.Queue()
    model_cancel = threading.Event()
    model_job = None
    models_requested = False

    def apply_agy_models(models):
        selected = agy_choices.get(agy_selection.get(), "")
        agy_choices.clear()
        agy_choices[AGY_DEFAULT] = ""
        for model_id, name in models.items():
            label = name if name not in agy_choices else f"{name} ({model_id})"
            agy_choices[label] = model_id
        if selected and selected not in agy_choices.values():
            agy_choices[f"{selected} (unavailable)"] = selected
        agy_model.configure(values=tuple(agy_choices))
        agy_selection.set(next(label for label, model_id in agy_choices.items() if model_id == selected))

    def apply_agy_efforts(efforts):
        selected = agy_effort_choices.get(agy_effort.get(), "")
        agy_effort_choices.clear()
        agy_effort_choices[AGY_EFFORT_DEFAULT] = ""
        for value, label in efforts.items():
            display = label if label not in agy_effort_choices else f"{label} ({value})"
            agy_effort_choices[display] = value
        agy_effort_box.configure(values=tuple(agy_effort_choices))
        agy_effort.set(next((label for label, value in agy_effort_choices.items() if value == selected),
                            AGY_EFFORT_DEFAULT))

    def poll_agy_models():
        nonlocal model_job
        try:
            catalog_result, message = model_events.get_nowait()
        except queue.Empty:
            model_job = dialog.after(40, poll_agy_models)
            return
        model_job = None
        refresh.configure(state="normal")
        agy_model.configure(state="readonly")
        if catalog_result is not None:
            models, efforts = catalog_result
            apply_agy_models(models)
            apply_agy_efforts(efforts)
        agy_status.set(message)

    def refresh_agy_models():
        nonlocal model_job, models_requested
        if model_job is not None:
            return
        models_requested = True
        if app.demo:
            return
        agy_status.set("Loading models…")
        refresh.configure(state="disabled")
        agy_model.configure(state="disabled")
        selected_model = agy_choices.get(agy_selection.get(), "")

        def query_models():
            try:
                available = agy_catalog(model_cancel, selected_model)
                message = "" if available[0] else "AGY did not advertise models for this account."
            except Cancelled:
                return
            except CainError as exc:
                available, message = None, str(exc)
            except (OSError, ValueError):
                available, message = None, "Couldn't load AGY models. Try Refresh or open Account."
            model_events.put((available, message))

        threading.Thread(target=query_models, daemon=True).start()
        model_job = dialog.after(40, poll_agy_models)

    refresh = ttk.Button(agy_section, text="Refresh models", command=refresh_agy_models)
    refresh.grid(row=3, column=0, columnspan=2, sticky="w")
    agy_model.bind("<<ComboboxSelected>>", lambda _: refresh_agy_models())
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
    note(answers, 8, "Cain keeps recent questions and one game image while open. "
         "Your saved character and goal are available next time.")

    def update_efforts(*_):
        choices = ("", *(catalog or {}).get(model.get().strip(), EFFORTS))
        labels = [EFFORT_LABELS[level] for level in choices]
        effort_box.configure(values=labels)
        if effort.get() not in labels:
            effort.set(EFFORT_LABELS[""])

    def show_provider(*_):
        nonlocal catalog
        if provider.get() == "Codex":
            agy_section.grid_remove()
            codex_section.grid(row=1, column=0, columnspan=2, sticky="ew")
            if catalog is None:
                catalog = codex_catalog()
                codex_model.configure(values=tuple(dict.fromkeys((DEFAULT_MODEL, *catalog, model.get()))))
                update_efforts()
        else:
            codex_section.grid_remove()
            agy_section.grid(row=1, column=0, columnspan=2, sticky="ew")
            if not models_requested:
                refresh_agy_models()

    model.trace_add("write", update_efforts)
    provider.trace_add("write", show_provider)
    show_provider()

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
    pause = tk.StringVar(value=f"{saved.silence_seconds:g}")
    field(controls, 0, "Mic button pause", pause, [f"{value:g}" for value in PAUSES], name="silence_seconds")
    note(controls, 1, "Seconds after you finish speaking to point at the item. Hold Shift until the checkmark to compare.")
    desktop = tk.BooleanVar(value=saved.desktop_capture)
    spoken = tk.BooleanVar(value=saved.spoken_words)
    ttk.Checkbutton(controls, text="Let Cain capture the desktop outside Diablo", variable=desktop).grid(
        row=2, column=0, columnspan=2, sticky="w", pady=(6, 3))
    note(controls, 3, "Captured images go to the selected provider. With this off, you can still ask without an image.")
    ttk.Checkbutton(controls, text="Show answer words as spoken", variable=spoken).grid(
        row=4, column=0, columnspan=2, sticky="w", pady=3)

    footer = ttk.Frame(frame)
    footer.pack(fill="x", pady=(12, 0))
    error = tk.StringVar()
    ttk.Label(frame, textvariable=error, wraplength=408).pack(anchor="w", pady=(5, 0))

    def save():
        if provider.get() == "Codex":
            model_value = model.get().strip()
            if model_value == DEFAULT_MODEL:
                model_value = ""
            if model_value and not model_slug(model_value):
                error.set("Enter a Codex model ID, or choose Codex default.")
                tabs.select(answers)
                return
            level = next(value for value, label in EFFORT_LABELS.items() if label == effort.get())
            provider_values = {"provider": "codex", "codex_model": model_value, "reasoning_effort": level}
        else:
            provider_values = {"provider": "agy", "agy_model": agy_choices[agy_selection.get()],
                               "agy_effort": agy_effort_choices[agy_effort.get()]}
        try:
            app.update_preferences(replace(saved, **provider_values,
                                           game_profile=profile.get("1.0", "end").strip()[:1200],
                                           voice_rate=rate.get(), microphone=mic.get(),
                                           silence_seconds=float(pause.get()), spoken_words=spoken.get(),
                                           desktop_capture=desktop.get()))
        except OSError:
            error.set("Cain could not save your preferences. Check the folder and try again.")
            return
        dialog.destroy()

    def account():
        try:
            app.account("codex" if provider.get() == "Codex" else "agy")
        except OSError:
            error.set("Cain could not open account settings.")
            return
        dialog.destroy()

    def close_preview(event):
        if event.widget is dialog:
            model_cancel.set()
            if model_job is not None:
                dialog.after_cancel(model_job)
            if preview_cancel:
                preview_cancel.set()
                preview.stop()

    ttk.Button(footer, text="Account", command=account).pack(side="left")
    ttk.Button(footer, name="save", text="Save changes", command=save).pack(side="right")
    ttk.Button(footer, text="Cancel", command=dialog.destroy).pack(side="right", padx=8)
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    dialog.bind("<Destroy>", close_preview)
    return dialog

"""Per-user Cain preferences and the local Codex model catalog."""
from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import re
from .character import validate_character

EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra")
PAUSES = (1.5, 2, 3, 4)
DEFAULT_MIC_PAUSE = 2


def model_slug(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value) is not None


@dataclass(frozen=True)
class Preferences:
    game_profile: str = ""
    voice_rate: int = 0
    microphone: str = ""
    provider: str = "agy"
    agy_model: str = ""
    agy_effort: str = "low"
    codex_model: str = ""
    # Keep existing installations on the same fast setting until changed.
    reasoning_effort: str = "low"
    silence_seconds: float = DEFAULT_MIC_PAUSE
    desktop_capture: bool = True
    spoken_words: bool = True
    character: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path):
        try:
            values = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(values, dict):
            return cls()

        def string(key):
            value = values.get(key)
            return value if isinstance(value, str) else ""

        rate = values.get("voice_rate")
        model = string("codex_model")
        effort = values.get("reasoning_effort", "low")
        pause = values.get("silence_seconds")
        return cls(
            game_profile=string("game_profile")[:1200],
            voice_rate=max(-5, min(5, rate)) if type(rate) is int else 0,
            microphone=string("microphone"),
            provider="codex" if values.get("provider") == "codex" else "agy",
            agy_model=string("agy_model").strip()[:256],
            agy_effort=string("agy_effort").strip()[:128] if "agy_effort" in values else "low",
            codex_model=model if model_slug(model) else "",
            reasoning_effort=effort if effort in ("", *EFFORTS) else "low",
            silence_seconds=pause if type(pause) in (int, float) and pause in PAUSES else DEFAULT_MIC_PAUSE,
            desktop_capture=values.get("desktop_capture") is not False,
            spoken_words=values.get("spoken_words") is not False,
            character=validate_character(values.get("character")),
        )

    def save(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8")
        temp.replace(path)


def codex_catalog():
    home = os.environ.get("CODEX_HOME")
    # Only the model cache is read. Credentials stay with the Codex CLI.
    folder = Path(home) if home else Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Cain" / "codex"
    try:
        rows = json.loads((folder / "models_cache.json").read_text(encoding="utf-8"))["models"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    if not isinstance(rows, list):
        return {}

    catalog = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("visibility") != "list":
            continue
        slug = row.get("slug")
        if not model_slug(slug) or "image" not in (row.get("input_modalities") or ()):
            continue
        levels = row.get("supported_reasoning_levels") or []
        catalog[slug] = tuple(item["effort"] for item in levels
                              if isinstance(item, dict) and item.get("effort") in EFFORTS)
    return catalog

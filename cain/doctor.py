"""Local installation checks; no screenshot, microphone recording or AI calls."""
import importlib.util
from pathlib import Path
import sys
from .engine import find_codex
from .agy import find_agy


def main():
    good = True
    for module in ("tkinter", "PIL", "numpy", "sounddevice", "faster_whisper"):
        found = importlib.util.find_spec(module) is not None
        print(f"{'OK' if found else 'MISSING'}  {module}")
        good &= found
    try:
        if "codex" in sys.argv[1:]:
            print("OK  Codex installed: " + str(find_codex()))
        else:
            print("OK  Antigravity installed: " + str(find_agy()))
    except Exception as exc:
        print(str(exc))
        good = False
    speech = Path(__file__).with_name("WindowsSpeech.exe").is_file()
    print("OK  Windows speech helper" if speech else "MISSING  WindowsSpeech.exe")
    good &= speech
    print("Game capture and microphone checks require an interactive session.")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())

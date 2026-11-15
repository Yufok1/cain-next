"""Local voice capture. A press starts listening; a natural pause submits."""
import json
import os
from pathlib import Path
import queue
import sys
import threading
import time
from contextlib import ExitStack


def emit(**data):
    print(json.dumps(data), flush=True)


def cache_dir():
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Cain" / "models"


def load_model(warm=False):
    from faster_whisper import WhisperModel
    return WhisperModel("base.en", device="cpu", compute_type="int8",
                        download_root=str(cache_dir()), local_files_only=not warm)


def cue(ready):
    import winsound
    try:
        if ready:
            winsound.Beep(988, 85)
            winsound.Beep(1319, 105)
        else:
            winsound.Beep(523, 85)
    except OSError:
        pass


def record(sd, preferred, finished, report, tone=cue, held=None, pause=2):
    import numpy as np
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    from .microphone import recording_inputs

    # Buddy/Copilot use unpadded voice boundaries: padding the last word
    # delays submission and makes the silence timer feel unresponsive.
    vad = VadOptions(threshold=.32, min_speech_duration_ms=120,
                     min_silence_duration_ms=100, speech_pad_ms=0)
    incoming = queue.Queue(maxsize=2400)
    chunks, microphone_names = {}, {}
    selected = None

    def callback_for(index):
        def callback(data, count, timing, status):
            if finished.is_set():
                return
            try:
                incoming.put_nowait((index, data[:, 0].copy()))
            except queue.Full:
                pass
        return callback

    with ExitStack() as opened:
        rates = {}
        opened_names = set()
        for index, name, rate, key in recording_inputs(sd, preferred):
            if finished.is_set():
                break
            if key in opened_names:
                continue
            try:
                stream = sd.InputStream(device=index, channels=1, samplerate=rate,
                                        blocksize=max(1, round(rate * .03)), dtype="float32",
                                        callback=callback_for(index))
                opened.callback(stream.close)
                stream.start()
            except (ValueError, OSError, sd.PortAudioError):
                continue
            opened_names.add(key)
            chunks[index], rates[index], microphone_names[index] = [], rate, name
            if len(rates) >= 4:
                break
        if not rates:
            if not finished.is_set():
                report(error="I couldn't open a microphone. Check that your mic is connected and unmuted.")
            return "", ""
        report(status="listening")
        if held is None:
            threading.Thread(target=tone, args=(True,), daemon=True).start()

        def collect(index, frame):
            if index not in rates or (selected is not None and selected != index):
                return
            rate = rates[index]
            if rate != 16000:
                positions = np.arange(round(len(frame) * 16000 / rate)) * rate / 16000
                frame = np.interp(positions, np.arange(len(frame)), frame).astype(np.float32)
            chunks[index].append(frame)

        started = checked = time.monotonic()
        while True:
            try:
                collect(*incoming.get(timeout=.015))
            except queue.Empty:
                pass
            now = time.monotonic()
            released = finished.is_set()
            if released:
                opened.close()
                for _ in range(incoming.qsize()):
                    try:
                        collect(*incoming.get_nowait())
                    except queue.Empty:
                        break
            holding = held is not None and held.is_set()
            timed_out = not holding and now - started >= (9 if selected is None else 25)
            if not (released or timed_out) and now - checked < .25:
                continue
            checked = now
            best_duration = 0
            gap = 0.0
            for index in ([selected] if selected is not None else rates):
                if not chunks[index]:
                    continue
                tail = np.concatenate(chunks[index][-int((pause + 0.8) / .03):])
                spans = get_speech_timestamps(tail, vad, sampling_rate=16000)
                if selected is not None:
                    gap = (len(tail) - (spans[-1]["end"] if spans else 0)) / 16000
                else:
                    duration = sum(span["end"] - span["start"] for span in spans)
                    if duration > best_duration:
                        best_index, best_duration = index, duration
            if best_duration:
                selected = best_index
                report(status="hearing")
            if released or timed_out or (not holding and gap >= pause):
                break
        if selected is None:
            return "", ""
        samples = np.concatenate(chunks[selected])
    report(status="transcribing")
    tone(False)
    segments, _ = load_model().transcribe(samples, language="en", beam_size=1)
    return " ".join(part.text.strip() for part in segments).strip(), microphone_names[selected]


def main():
    import argparse
    import sounddevice as sd
    parser = argparse.ArgumentParser()
    parser.add_argument("--warm", action="store_true")
    parser.add_argument("--microphone", default="")
    parser.add_argument("--hold", action="store_true")
    parser.add_argument("--listen", action="store_true")
    args = parser.parse_args()
    if args.warm:
        load_model(warm=True)
        emit(ready=True)
        return
    if args.listen:
        import numpy as np
        from faster_whisper.vad import get_speech_timestamps
        get_speech_timestamps(np.zeros(16000, dtype=np.float32))
        from .microphone import recording_inputs
        first = sys.stdin.readline()
        if not first:
            return
        request = json.loads(first)
    else:
        request = {"microphone": args.microphone, "hold": args.hold, "pause": 2}
    finished = threading.Event()
    held = threading.Event()
    if request["hold"]:
        held.set()

        def wait_for_release():
            sys.stdin.readline()
            finished.set()

        threading.Thread(target=wait_for_release, daemon=True).start()
    text, device = record(sd, request["microphone"], finished, emit,
                          held=held if request["hold"] else None, pause=request["pause"])
    emit(text=text, device=device)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        emit(error="The microphone or speech engine is unavailable. Check that your mic is connected and unmuted.")
        sys.exit(1)

"""Local voice capture after a mic click. A natural pause submits."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import queue
import sys
import threading
import time
from contextlib import ExitStack
from .preferences import DEFAULT_MIC_PAUSE


def emit(**data):
    print(json.dumps(data), flush=True)


def cache_dir():
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Cain" / "models"


def load_model(warm=False):
    from faster_whisper import WhisperModel
    return WhisperModel("base.en", device="cpu", compute_type="int8",
                        download_root=str(cache_dir()), local_files_only=not warm)


def cue():
    import winsound
    try:
        winsound.Beep(988, 85)
        winsound.Beep(1319, 105)
    except OSError:
        pass


class EarlyTranscript:
    """Transcribe during the submit pause. Use it only if no speech followed the snapshot."""

    def __init__(self, transcribe, lead=.5):
        self.transcribe, self.lead = transcribe, lead
        self.job = None

    def consider(self, gap, speech_end, snapshot):
        if gap < self.lead or speech_end <= 0:
            return
        if self.job is not None and (self.job[1].is_alive() or speech_end <= self.job[0]):
            return
        samples = snapshot()
        holder = {}

        def run():
            try:
                holder["text"] = self.transcribe(samples)
            except Exception:
                pass  # The full transcription after the pause reports real errors.

        thread = threading.Thread(target=run, daemon=True)
        self.job = (len(samples), thread, holder)
        thread.start()

    def result(self, speech_end):
        if self.job is None:
            return None
        covered, thread, holder = self.job
        if speech_end > covered:
            return None
        thread.join()
        return holder.get("text") or None


def record(sd, preferred, report, *, pause=DEFAULT_MIC_PAUSE, get_model=load_model, tone=cue):
    import numpy as np
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    from .microphone import recording_inputs

    # Buddy/Copilot use unpadded voice boundaries: padding the last word
    # delays submission and makes the silence timer feel unresponsive.
    vad = VadOptions(threshold=.32, min_speech_duration_ms=120,
                     min_silence_duration_ms=100, speech_pad_ms=0)
    incoming = queue.Queue(maxsize=2400)
    chunks, heard, microphone_names = {}, {}, {}
    selected = None
    speech_end = 0

    def transcribe(samples):
        segments, _ = get_model().transcribe(samples, language="en", beam_size=1)
        return " ".join(part.text.strip() for part in segments).strip()

    # The silence that submits a question is also time to transcribe it. Start
    # about 1.2 s before the pause ends, the measured transcription time plus
    # margin. This never submits early: speech after the snapshot discards it.
    early = EarlyTranscript(transcribe, lead=max(.5, pause - 1.2))

    def callback_for(index):
        def callback(data, count, timing, status):
            try:
                incoming.put_nowait((index, data[:, 0].copy()))
            except queue.Full:
                pass
        return callback

    with ExitStack() as opened:
        rates = {}
        opened_names = set()
        for index, name, rate, key in recording_inputs(sd, preferred):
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
            chunks[index], heard[index], rates[index], microphone_names[index] = [], 0, rate, name
            if len(rates) >= 4:
                break
        if not rates:
            report(error="I couldn't open a microphone. Check that your mic is connected and unmuted.")
            return "", ""
        report(status="listening")
        threading.Thread(target=tone, daemon=True).start()

        def collect(index, frame):
            if index not in rates or (selected is not None and selected != index):
                return
            rate = rates[index]
            if rate != 16000:
                positions = np.arange(round(len(frame) * 16000 / rate)) * rate / 16000
                frame = np.interp(positions, np.arange(len(frame)), frame).astype(np.float32)
            chunks[index].append(frame)
            heard[index] += len(frame)

        started = checked = time.monotonic()
        while True:
            try:
                collect(*incoming.get(timeout=.015))
            except queue.Empty:
                pass
            # VAD and stream startup can accumulate frames. Classify the
            # currently queued audio before declaring that the pause ended.
            for _ in range(incoming.qsize()):
                try:
                    collect(*incoming.get_nowait())
                except queue.Empty:
                    break
            now = time.monotonic()
            timed_out = now - started >= (9 if selected is None else 25)
            if not timed_out and now - checked < .25:
                continue
            checked = now
            best_duration = 0
            best_end = 0
            gap = 0.0
            for index in ([selected] if selected is not None else rates):
                if not chunks[index]:
                    continue
                tail = np.concatenate(chunks[index][-int((pause + 0.8) / .03):])
                spans = get_speech_timestamps(tail, vad, sampling_rate=16000)
                if selected is not None:
                    if spans:
                        speech_end = max(speech_end, heard[index] - len(tail) + spans[-1]["end"])
                    gap = (heard[index] - speech_end) / 16000
                else:
                    duration = sum(span["end"] - span["start"] for span in spans)
                    if duration > best_duration:
                        best_index, best_duration = index, duration
                        best_end = heard[index] - len(tail) + spans[-1]["end"]
            if best_duration:
                selected = best_index
                speech_end = best_end
                report(status="hearing")
            if timed_out or gap >= pause:
                break
            if selected is not None:
                early.consider(gap, speech_end, lambda: np.concatenate(chunks[selected]))
        if selected is None:
            return "", ""
        samples = np.concatenate(chunks[selected])
    report(status="transcribing")
    text = early.result(speech_end)
    if text is None:
        text = transcribe(samples)
    else:
        report(status="early_transcript_reused")
    return text, microphone_names[selected]


def main():
    import argparse
    import sounddevice as sd
    parser = argparse.ArgumentParser()
    parser.add_argument("--warm", action="store_true")
    parser.add_argument("--microphone", default="")
    parser.add_argument("--listen", action="store_true")
    args = parser.parse_args()
    if args.warm:
        load_model(warm=True)
        emit(ready=True)
        return
    if args.listen:
        import numpy as np
        from faster_whisper.vad import get_speech_timestamps
        with ThreadPoolExecutor(max_workers=1) as loader:
            # The process can page in the model while waiting for a click.
            # Mic streams are opened only after receiving that request.
            model = loader.submit(load_model)
            get_speech_timestamps(np.zeros(16000, dtype=np.float32))
            first = sys.stdin.readline()
            if not first:
                return
            request = json.loads(first)
            text, device = record(sd, request["microphone"], emit, pause=request["pause"],
                                  get_model=model.result)
    else:
        text, device = record(sd, args.microphone, emit)
    emit(text=text, device=device)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        emit(error="The microphone or speech engine is unavailable. Check that your mic is connected and unmuted.")
        sys.exit(1)

"""Early transcription during the submit pause must never change what was heard."""
import threading
import time
import types
import unittest
from unittest.mock import Mock, patch

import numpy as np

from cain.hearing import EarlyTranscript, record


class EarlyTranscriptTests(unittest.TestCase):
    def test_reuses_snapshot_when_no_speech_followed(self):
        calls = []
        early = EarlyTranscript(lambda samples: calls.append(len(samples)) or "text", lead=.8)
        early.consider(.8, 1000, lambda: np.zeros(1500))
        self.assertEqual(early.result(1000), "text")
        self.assertEqual(calls, [1500])

    def test_waits_for_its_lead_before_starting(self):
        transcribe = Mock(return_value="text")
        early = EarlyTranscript(transcribe, lead=.8)
        early.consider(.79, 1000, lambda: np.zeros(1500))
        self.assertIsNone(early.result(1000))
        transcribe.assert_not_called()

    def test_discards_snapshot_when_speech_resumed(self):
        early = EarlyTranscript(lambda samples: "partial", lead=.8)
        early.consider(.8, 1000, lambda: np.zeros(1500))
        self.assertIsNone(early.result(2500))

    def test_new_snapshot_after_resumed_speech(self):
        early = EarlyTranscript(lambda samples: f"{len(samples)} samples", lead=.8)
        early.consider(.8, 1000, lambda: np.zeros(1500))
        early.job[1].join()
        early.consider(.8, 1000, lambda: np.zeros(9999))   # same speech: no new job
        self.assertEqual(early.job[0], 1500)
        early.consider(.8, 2500, lambda: np.zeros(3000))
        self.assertEqual(early.result(2500), "3000 samples")

    def test_failed_early_attempt_falls_back(self):
        def broken(samples):
            raise RuntimeError("model unavailable")
        early = EarlyTranscript(broken, lead=.8)
        early.consider(.8, 1000, lambda: np.zeros(1500))
        self.assertIsNone(early.result(1000))

    def test_empty_early_attempt_falls_back(self):
        early = EarlyTranscript(lambda _: "", lead=.8)
        early.consider(.8, 1000, lambda: np.zeros(1500))
        self.assertIsNone(early.result(1000))

    def test_discarding_an_obsolete_snapshot_does_not_wait_for_it(self):
        release = threading.Event()
        early = EarlyTranscript(lambda _: "obsolete" if release.wait(3) else "", lead=.8)
        early.consider(.8, 1000, lambda: np.zeros(1500))
        try:
            self.assertIsNone(early.result(2500))
            self.assertTrue(early.job[1].is_alive())
        finally:
            release.set()
            early.job[1].join()


def fake_vad(samples, options=None, sampling_rate=16000):
    """Speech wherever the fixture is non-silent."""
    voiced = np.abs(samples) > .1
    edges = np.flatnonzero(np.diff(np.concatenate(([0], voiced.astype(np.int8), [0]))))
    return [{"start": int(start), "end": int(end)} for start, end in zip(edges[::2], edges[1::2])]


class FakeAudio:
    """One 16 kHz input that plays a scripted list of (seconds, loud) segments in real time."""

    def __init__(self, script):
        self.script = script
        self.PortAudioError = OSError
        self.default = types.SimpleNamespace(device=(0, 0))

    def query_hostapis(self):
        return [{"name": "WASAPI"}]

    def query_devices(self):
        return [{"name": "Fixture mic", "hostapi": 0, "max_input_channels": 1, "default_samplerate": 16000}]

    def InputStream(self, callback, blocksize, **_):
        stop = threading.Event()

        def play():
            for seconds, loud in self.script:
                for _ in range(round(seconds / .03)):
                    if stop.is_set():
                        return
                    callback(np.full((blocksize, 1), .5 if loud else 0, dtype=np.float32), blocksize, None, None)
                    time.sleep(.03)

        thread = threading.Thread(target=play, daemon=True)
        return types.SimpleNamespace(start=thread.start, close=stop.set)


class RecordTests(unittest.TestCase):
    def listen(self, script, first_delay=0):
        bursts = []

        def transcribe(samples, **_):
            count = len(fake_vad(samples))
            if not bursts:
                time.sleep(first_delay)
            bursts.append(count)
            return [types.SimpleNamespace(text=f" {count} spoken parts")], None

        statuses = []
        model = types.SimpleNamespace(transcribe=transcribe)
        with patch("faster_whisper.vad.get_speech_timestamps", fake_vad):
            text, device = record(FakeAudio(script), "", lambda **message: statuses.append(message),
                                  pause=1.5, get_model=lambda: model, tone=lambda: None)
        return text, device, bursts, statuses

    def test_question_is_ready_when_the_pause_ends(self):
        text, device, bursts, statuses = self.listen([(.6, True), (4, False)])
        self.assertEqual((text, device), ("1 spoken parts", "Fixture mic (WASAPI)"))
        self.assertEqual(bursts, [1], "the early transcript should be reused, not redone")
        self.assertIn({"status": "transcribing"}, statuses)
        self.assertIn({"status": "early_transcript_reused"}, statuses)

    def test_speaking_again_after_a_short_pause_is_not_cut_off(self):
        text, _, bursts, _ = self.listen([(.6, True), (.9, False), (.6, True), (4, False)])
        self.assertEqual(text, "2 spoken parts")
        self.assertEqual(bursts[-1], 2)

    def test_slow_early_transcript_never_replaces_later_speech(self):
        # The first early transcript is still running when the second
        # sentence's pause ends. It covers only the first sentence.
        text, _, bursts, _ = self.listen([(.6, True), (.9, False), (.6, True), (2.5, False)], first_delay=4)
        self.assertEqual(text, "2 spoken parts")
        self.assertIn(2, bursts)


if __name__ == "__main__":
    unittest.main()

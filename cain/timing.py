"""Local stage timings. Record durations and status without player input."""
import json
import logging
from logging.handlers import RotatingFileHandler
import time


def timing_logger(folder):
    try:
        folder.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(folder / "timings.log", maxBytes=65536, backupCount=1, encoding="utf-8")
    except OSError:
        return None
    logger = logging.Logger("Cain timings")
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    logger.addHandler(handler)
    return logger


class RequestTiming:
    def __init__(self, logger, mode, pause, provider):
        self.logger = logger
        self.started = time.perf_counter()
        self.mode = mode
        self.provider = provider
        self.pause_ms = round(pause * 1000)
        self.milestones = {}
        self.provider_ms = []
        self.provider_requests = []

    def mark(self, stage):
        self.milestones.setdefault(stage, round((time.perf_counter() - self.started) * 1000))

    def answer(self, engine, prompt, image, cancel, previous=None, *, flavor="plain"):
        started = time.perf_counter()
        stages = {}

        def track(stage):
            self.mark(stage)
            stages.setdefault(stage, round((time.perf_counter() - started) * 1000))

        try:
            return engine.answer(prompt, image, cancel, previous, flavor=flavor, track=track)
        finally:
            duration = round((time.perf_counter() - started) * 1000)
            images = [frame.size for frame in (image, previous) if frame is not None]
            self.provider_ms.append(duration)
            self.provider_requests.append({
                "kind": flavor,
                "image_sizes": images,
                "duration_ms": duration,
                "stages_ms": stages,
            })

    def finish(self, result):
        self.mark("finished")
        self.logger.info("%s", json.dumps({
            "mode": self.mode,
            "provider": self.provider,
            "result": result,
            "configured_pause_ms": self.pause_ms,
            "elapsed_ms": dict(self.milestones),
            "provider_ms": self.provider_ms,
            "provider_requests": self.provider_requests,
        }))

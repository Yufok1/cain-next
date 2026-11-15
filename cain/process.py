"""Only fixed helper programs are launched, never model-generated commands."""
import subprocess


def hidden():
    return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}


def terminate(proc):
    if proc and proc.poll() is None:
        proc.kill()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass

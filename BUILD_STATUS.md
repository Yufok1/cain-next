# Build status

## Update — 2026-12-12

Antigravity (AGY) is the default provider and Codex is optional. Changes from
a static review of the repository:

- Antigravity requests get the same time limit per thinking level as Codex:
  45 seconds at Low, more at higher levels. Before, every Antigravity request,
  web research included, stopped at 45 seconds.
- `read_url` is on the Antigravity deny list.
- Signing out of Antigravity also removes the data Antigravity kept in Cain's
  profile, then restores Cain's restricted settings.
- Error messages appear with the spoken words and stay under Last answer. A
  mic click while another Cain window is open is explained, and the cog menu
  greys out what can't run during a request.
- Cain.exe bundles the source and build script of its compiled parts:
  Launcher.cs, WindowsSpeech.cs and build_launcher.py.
- The UI smoke checks use a temporary settings folder. README lists how to
  run them.

Verified on Linux with Python 3.13:

- The Antigravity unit tests pass: 11, including 3 new ones. The new checks
  fail on the previous code.
- The rest of the unit suite gives the same results as before: 39 of 45
  collected tests pass, and the other 6 need Windows, tkinter or
  faster-whisper.
- Before this update, the application bundled in the committed Cain.exe was
  byte-identical to the source.

Not yet verified:

- Cain.exe has not been rebuilt and still runs the previous code. Rebuild it
  on Windows with `python build_launcher.py`.
- The UI smoke checks, including the changed and new ones, have not been run.
- Whether the installed Antigravity version honours Cain's settings and deny
  list, and whether web research still works with `read_url` denied.
- Everything in ACCEPTANCE.md.

## First build — 2026-11-14 (Codex only, superseded)

Implemented independently from the original repositories:

- Portable Cain.exe launcher with a custom icon and per-user bootstrap.
- Python/Node/Codex/dependency/model setup, resumable after errors.
- Dedicated Codex sign-in, sign-out and Desktop shortcut.
- Read, voice Ask, typed Ask, Stop, Replay and optional region selection.
- User-operated shortcuts, game-window-only screenshots and explicit refusal
  when the game is missing, minimized or not in front.
- Windows local speech, local Whisper recognition, a short character profile,
  previous-image comparisons and session-only conversation.
- Codex-only AI integration with execution/integration features disabled,
  read-only sandbox, temporary image files and a 45-second request deadline.

Verified during this build:

- 14 automated tests passed, covering capture boundaries, selection limits,
  request configuration, malformed responses and cancellation/deadline behavior.
- Python source compiled. All PowerShell scripts parsed without errors.
- Windows launcher compiled. The GUI and settings opened in preview mode.
- A visual check caught clipped controls at the initial window size; window
  sizing and control-containment checks were added before delivery.
- Original Cain and Buddy working changes were not altered.

Not yet verified:

- Full installation on a blank Windows machine.
- Live Codex screenshot inference: no command-line account was signed in.
- Reading accuracy, response latency, microphone usability or audible voice
  quality during a real Diablo session.
- Effective tool inventory on an authenticated Codex request and online-use
  acceptability under Blizzard's policy.

This is a runnable first build for supervised evaluation, not a deployment
certification. Use ACCEPTANCE.md before a player handoff.

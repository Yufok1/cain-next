# First build — 2026-11-14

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

# Cain

Read the game. Understand a choice. Keep playing.

Cain is an on-demand Windows screen assistant with a Diablo II: Resurrected specialty.
It uses Google Antigravity (AGY) by default for screenshot reading and questions.
Codex is available in Settings. Speech recognition and playback run locally.

## First use

1. Copy **Cain.exe** to the laptop's Desktop. You can unplug the USB drive after copying.
2. Double-click **Cain.exe**, the gold C icon. On first use it prepares private
   Python, the speech model and the selected provider.
   Progress is visible. If interrupted, open Cain again to retry.
3. Complete Google sign-in in the window that opens. A demo presenter can sign
   in for their own supervised demonstration. Use **Settings → Account / sign
   out** afterward; the next user signs in independently.
4. Open that same Desktop icon to play. Cain.exe always runs the files packaged
   with that EXE. Use CAIN.cmd to run the editable source checkout.

Requires 64-bit Intel/AMD Windows 10/11, internet, several GB of free disk space,
and a Google account with Antigravity access, or an OpenAI account for Codex.
Provider usage limits apply. Setup is
per Windows user. Its downloads and environments live in `%LOCALAPPDATA%\Cain`,
not on the USB drive. The distributed folder carries no credentials.

The launcher is currently unsigned. Windows may ask whether to run it.
`CAIN.cmd` is the source-visible fallback entry point. Nothing requests access
to the Diablo installation, account credentials or save folder.

## Play

Open Cain with or without Diablo. Click the red microphone, wait for it to turn
green or play the ready tone, and ask your question. Ask includes a local
Diablo reference covering the campaign, item basics,
selected recipes, Hammerdin skills, Warlock basics and lore.

Drag the status light to place the transparent controls. Cain remembers the
position on this PC. After speaking, point at what you want Cain to see. A
two-second pause submits your question by default. The checkmark means Cain
has taken the screenshot. A spinning ring means Cain is processing the request.
The small × beside the mic cancels recording. While Cain is processing or
speaking, the square stops the request. The far-left × closes Cain.

The words appear alongside speech in a strip up to two lines high and clear
after playback.
To read the full text, open the cog and choose **Last answer**.
When something goes wrong, Cain says what happened, shows it in the same strip
and keeps it under **Last answer**.
The cog also has **Read**, **Type a question**, **Choose reading area**, and
**Settings**. Read speaks the visible text. Choose reading area lets you drag
around part of the captured image.

Cain checks the preferred or Windows default input alongside available microphones
when you ask, and uses the input where it detects speech. If it cannot hear you,
Cain says so through its voice and small overlay. Settings has an optional
microphone picker.

When you Ask or Read, Cain briefly hides its controls. With Diablo in front it
captures the game window. Otherwise it captures the monitor under your pointer,
including visible windows, and sends that image to the selected provider.
Ask can still answer a question if a screenshot is unavailable. For in-game
screenshots use windowed or borderless display.

To compare equipment, click the mic and ask which item to equip. Leave the
pointer over the candidate and hold **Shift** until Cain shows the checkmark.
Cain captures Diablo's visible comparison with the Windows pointer position.
The microphone stream opens on a click and closes when recording ends or you
cancel it. **Ctrl+Alt+R** reads and **Ctrl+Alt+S** stops.

Settings has three tabs. **Answers** lets you choose Antigravity or Codex
and select that provider's model. The AGY list comes from your signed-in
account. Open **Account** to sign in to the selected provider, then reopen
Settings to pick a model. Cain defaults AGY to Low thinking when the model
supports it. Each provider has its own thinking-level setting.
Provider changes clear session
conversation context. **Voice** lets you preview the voice, set its pace, and test an
input. **Controls** lets you change the mic-button pause,
limit screenshots to Diablo, and show or hide words during playback.
Changing that profile clears comparison/conversation context. Start a fresh
session when switching characters. Recent answers and the previous image are
held in memory only and disappear on exit. The profile, explicitly saved
character facts, and voice setting persist.

For a comparison, show one item and ask/read it; then show the other and ask
how they compare. Cain labels the previous image as a past reference. It may
ask to see your equipped item or skill panel rather than guess.

## Try it on Windows

Open Calculator in Standard mode or another familiar window. Keep it in front,
click the mic, and ask “Where is the percent button?”
A coral arrow draws toward the button as Cain tells you where to look.
Ask “Which one?” to see it again, or “I still can’t see it” for a magnified
view beside the button. Cain also points when a spoken next step refers to a
visible control, item, or map landmark it can identify.
Keep the target visible while Cain answers. A mark clears when the target
changes. **Ctrl+Alt+S** stops the answer and clears the cue.

Say “Read this” to hear visible text, with signs and numbers preserved.
In Diablo, show the equipped and candidate items together or one after the other.
Say “Remember my character is a level 42 Paladin, offline, Nightmare” or
“Remember my goal is …” to save those facts on this PC. Say “Forget my character”
to clear them. “What should I work on?” uses that goal, your profile and visible game
state. Cain gives one next step when it has enough information.

The local Diablo catalog searches campaign references and 77 sourced legacy
runeword recipes. Recipe records carry source links and edition caveats.
Current D2R mode availability may require web verification.
Say “Look up …” to research any topic on the web. For “What is this worth?”,
Cain first identifies the visible item and rolls, then sends the relevant text
to web research. Sources appear under **Last answer**. Questions requiring
missing public facts can also trigger research. Asking prices and completed
trades are treated separately. Say “Repeat that” to hear the last answer again.

## Observation boundary

The application checks the foreground game window and captures visible pixels
on request. It does not read game memory, save files, packets, or hidden state;
inject code; modify game files; install mods; or send gameplay inputs.

Antigravity runs through its local ACP client with a separate Cain account
profile, a temporary workspace, and restricted tool permissions. It receives
attached screenshots through the provider protocol and may retain its own
local conversation data in the Cain runtime until you sign out. Signing out
removes it. Codex runs per request with normal user/project configuration ignored, a
read-only sandbox, and shell, computer/browser use, apps, plugins, hooks,
and multi-agent tools disabled. Text-only research requests enable Codex web
search. Ordinary questions and screenshot requests keep it disabled.
Screenshots are attached explicitly. Temporary image files are removed when
the request ends. With either provider, Low thinking requests are capped at
45 seconds. Higher thinking levels allow more time. Codex authentication is
stored by Codex in a separate per-user Cain directory.

Screenshots and questions are sent to the selected provider. Speech recognition and voice
playback run locally. Model recognition can still make mistakes. This is an
accessibility assistant, not a claim of Blizzard approval or zero account risk.
Do not treat the presence of an old mod manager in another folder as part of
this app. Online deployment still needs the policy review discussed separately.

## Status and checks

First implementation. Automated checks cover wrong-window refusal, changed
capture targets, selection boundaries, Codex command configuration, response
parsing and cancellation before launch. They do not establish reading accuracy,
account-policy approval or real game usability. See ACCEPTANCE.md.

Run **DOCTOR.cmd** for installation checks, **SETUP.cmd** to repair, or
**SIGN_IN.cmd** to manage the Cain account.

Developer tests: `python -m unittest discover -s tests -v`, then
`python tests/smoke_ui.py` for the Windows UI checks. The UI checks open
windows briefly and use a temporary settings folder.
Layout preview: `python run.py --demo` (does not capture the game or call AI).
Local timing diagnostics in `%LOCALAPPDATA%\Cain\timings.log` record request
stages and durations. They contain no audio, screenshots or question text.
AGY timing distinguishes writing the request to AGY from receiving its first
text and reports image dimensions for each provider call.
An `early_transcript_reused` entry means Cain started transcribing during the
submit pause and used that result. The screenshot still happens when the pause
ends.

## Provenance

Built from the observation-first design of Cain and the voice/cancellation,
setup and tool-boundary lessons in Buddy. Window targeting and Windows speech
patterns are adapted from those projects; no imports depend on either checkout.
Copyright (C) 2026 Jeff Towers. AGPL-3.0-or-later; see LICENSE.

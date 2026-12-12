# Acceptance before a player trial

This file records engineering checks only. Do not add personal histories,
diagnoses, account identifiers, credentials or raw player transcripts.

- [ ] Clean Windows 10/11 x64 installation: copy folder, open Cain.exe, finish
  setup/sign-in, and start from the new desktop shortcut after reboot.
- [ ] Interrupt installation during a download; restart and complete it.
- [ ] Copy/move the folder to a path with spaces; run it and refresh shortcut.
- [ ] Sign out the demonstration account; sign in a different account. No old
  conversation or comparison persists. Confirm the intended account with the
  provider: Google for Antigravity, OpenAI for Codex. After an Antigravity
  sign-out, `%LOCALAPPDATA%\Cain\agy-profile` holds only
  `antigravity-cli\settings.json`, and an Antigravity sign-in made outside Cain
  on the same PC is not reused. Saved character details and goal stay on the
  PC until someone says "Forget my character".
- [ ] With Diablo closed, Ask a general Diablo question and Read text on the
  pointer's monitor. With Diablo in front, verify only its client area is used.
  If that target changes during capture, discard the frame.
- [ ] With Calculator open, ask Cain to point to and zoom in on the percent
  button. Verify the cue appears over the target, clicks pass through the
  visible stroke, the current window keeps focus, and the cue fades or clears
  when the target changes.
- [ ] Ask for a seasonal or trade lookup using an exact item and mode. Check
  that the sources in Last answer match the date and ruleset Cain reports,
  and that asking prices are identified as such.
- [ ] Click the mic, ask about a real item, and move to its tooltip after the
  question. Verify the full question reaches Cain and the checkmark appears
  only after capture. Repeat with game audio audible.
- [ ] Read a real item tooltip at the player's resolution. Check each name,
  sign, number and unit against the visible text. Repeat with a quest or skill
  panel and with a selected reading area.
- [ ] Hold Shift until the checkmark when Diablo shows both tooltips.
  Use a pair with a gain and a loss. Check which item Cain calls equipped and
  verify the direction and amount of both changes.
- [ ] Show the equipped item and candidate separately. Confirm Cain handles
  their roles correctly, and asks for evidence when a stat is unreadable or the
  previous image is unrelated. Change character and reset the session.
- [ ] Show the automap or quest log. Ask where you are and where to go next.
  Check the area name, quest objective and the first action Cain gives.
- [ ] Time click to mic ready, last word to capture, capture to answer and
  answer to first speech. Verify the ring animates during processing and
  stops when answering, cancelling or failing. Check that the full reply is
  spoken and can be read in Last answer. Test lost internet and timeout.
  Repeat at a higher thinking level with each provider: a longer answer must
  not stop at 45 seconds.
- [ ] Click the mic and say nothing until Cain gives up. Cain says the
  message, shows it in the strip and keeps it under Last answer.
  With Settings open, a mic click explains why nothing started.
- [ ] Stop during recording, Antigravity or Codex processing, and speech;
  immediately start a new request. An old request must not speak or
  overwrite the new answer.
- [ ] Review effective Codex restrictions on the installed version and verify
  attempted tool use cannot control the computer. Configuration tests alone
  are not a full runtime security audit.
- [ ] Review effective Antigravity restrictions on the installed agy version:
  file, command, MCP and URL tools are refused (see
  `%LOCALAPPDATA%\Cain\agy-profile\antigravity-cli\settings.json`), web
  search runs only for research questions, and research still answers with
  `read_url` denied. Record the agy version and whether Cain used its own copy
  or an Antigravity install that was already on the PC.
- [ ] Determine online-use policy acceptability with Blizzard. Technical
  observation boundaries are not a guarantee against account enforcement.

Keep unsupported exact game facts out of recommendations. A sourced reference
catalog of all items and build-specific numeric optimization are future work.
Ask uses a bundled field reference, current evidence, the explicit profile and short session context.

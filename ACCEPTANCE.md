# Acceptance before a player trial

This file records engineering checks only. Do not add personal histories,
diagnoses, account identifiers, credentials or raw player transcripts.

- [ ] Clean Windows 10/11 x64 installation: copy folder, open Cain.exe, finish
  setup/sign-in, and start from the new desktop shortcut after reboot.
- [ ] Interrupt installation during a download; restart and complete it.
- [ ] Copy/move the folder to a path with spaces; run it and refresh shortcut.
- [ ] Sign out the demonstration account; sign in a different account. No old
  conversation or comparison persists. Confirm the intended account in OpenAI.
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
- [ ] Hover a real item and hold the talk key. Start speaking as you press it,
  pause briefly while still holding, then release. Verify the whole question
  reaches Cain, the tooltip stays visible and speech starts without another
  click. Repeat with game audio audible, then test the overlay mic button.
- [ ] Read a real item tooltip at the player's resolution. Check each name,
  sign, number and unit against the visible text. Repeat with a quest or skill
  panel and with a selected reading area.
- [ ] Compare from Diablo's native Compare tooltip when it shows both items.
  Use a pair with a gain and a loss. Check which item Cain calls equipped and
  verify the direction and amount of both changes.
- [ ] Show the equipped item and candidate separately. Confirm Cain handles
  their roles correctly, and asks for evidence when a stat is unreadable or the
  previous image is unrelated. Change character and reset the session.
- [ ] Show the automap or quest log. Ask where you are and where to go next.
  Check the area name, quest objective and the first action Cain gives.
- [ ] Time release-to-first-speech. Verify the full answer is spoken, only two
  lines appear at a time, and Replay repeats it. Test lost internet and timeout.
- [ ] Stop during recording, Codex processing and speech; immediately start a
  new request. An old request must not speak or overwrite the new answer.
- [ ] Review effective Codex restrictions on the installed version and verify
  attempted tool use cannot control the computer. Configuration tests alone
  are not a full runtime security audit.
- [ ] Determine online-use policy acceptability with Blizzard. Technical
  observation boundaries are not a guarantee against account enforcement.

Keep unsupported exact game facts out of recommendations. A sourced reference
catalog of all items and build-specific numeric optimization are future work.
Ask uses a bundled field reference, current evidence, the explicit profile and short session context.

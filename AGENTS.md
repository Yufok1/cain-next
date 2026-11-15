# Cain development

- Keep this project independent of the original Cain and Buddy checkouts.
- Observation only: no synthesized inputs, game-process access, game-file
  access, mods, or automatic focus changes. Capture must fail closed.
- Keep personal history and medical details out of every artifact and prompt.
- No credentials or screenshots in the project or logs. Cain's account state
  belongs to Codex in the per-user runtime folder, outside the copied project.
- Codex is the only remote AI service. Local speech components are permitted.
- UI changes happen only on the Tk thread. Cancelled work cannot publish late
  results. Keep Read independent of advice and previous character context.
- Run tests for changes to capture, cancellation, installer or Codex boundaries.
- A successful unit suite does not certify account safety or gameplay accuracy.

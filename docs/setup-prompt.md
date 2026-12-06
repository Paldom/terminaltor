# Setup prompt: terminal demos for your project

Paste the block below as one message into a Claude Code session in the project
you want to demo (terminaltor skills installed). It drives the full pipeline —
storyboarded, scripted and/or captured sessions → redaction → render — with
verification gates between stages. Adjust the bracketed bits first.

```
/goal Produce terminal demo assets for this project using the terminaltor skills, then stop. NEVER run git commit or git push - leave artifacts and sources in the working tree for me.

Deliverables: [a README hero GIF of the quickstart] [a 1920x1080 30fps clip of the same story for my video] [docs/demo/ as the asset directory].

House style, every path: large type (storyboards at most 72x18 cells, captures 80x20, tapes FontSize 32+), highlights only (a few output lines per step, the key line emphasised), nothing personal on screen (no username, hostname, home path, real address or credential - mock them).

Plan of record (ordering is a constraint):
1. DECIDE the path per asset. Tutorial, explainer or marketing clip, or anything showing an AI agent or a skill -> cast-storyboard (mocked, nothing runs). Demo that must stay in sync with a real CLI -> tape-demo. Authentic run whose real output is the point -> cast-record. Never mix paths for one asset; never type `claude -p` into a tape.
2. STORYBOARD PATH (cast-storyboard): run the real thing once (or read its transcript/help) so every line is true; write <name>.json (claude/prompt/tool/say or cmd steps, numbers in out to elide, **key phrases** highlighted, "mark" on story beats); compile with the bundled storyboard_cast.py --screens. Gate: exit 0 and the screens read right; fix errors by cutting text, never by widening the screen or --no-leak-check.
3. SCRIPTED PATH (tape-demo): start from the skill's template (FontSize 32, 1280x720); Set lines on top; trim and highlight real output with hidden shell shims; Wait /regex/ instead of long Sleeps; fake values only. Gate: `vhs validate <tape>` passes, `vhs <tape>` renders, a frame was inspected.
4. CAPTURE PATH (cast-record): clean temp dir, generic prompt, fake creds; `asciinema rec --headless --window-size 80x20 -i 2 -c <cmd> --overwrite <name>.raw.cast`. Gate: header line is valid JSON. The raw cast stays untracked.
5. REDACT (cast-redact) - required for every captured cast before it is rendered, committed, or shown to me: bundled redact_cast.py --scan --mock first (never read the raw cast into context); apply with --mock to <name>.cast (new file). Gate: rescan exits 0. If a real credential was recorded, tell me to rotate it.
6. RENDER (cast-render) from storyboard or redacted casts. README GIF: `agg --theme github-dark --font-size 20 --fps-cap 24 --idle-time-limit 2` (or brand hex list), then `gifsicle -O3 --lossy=80 --colors 128`. Video segment: the bundled render_clip.py --size <WxH> --fps <N>, one clip per story beat with --select marker:a..marker:b when I asked for segments. Gate: GIF <= 10 MB reported; the script's OK line shows the requested canvas and fps with no small-type warning.
7. EMBED: put each asset with its regeneration source (.json, .tape or .cast) under [docs/demo/], wire the README image reference, note MP4s must be uploaded as GitHub attachments (click-to-play).

Parallelism: multiple assets may run in parallel ONLY on disjoint files; redaction of a cast must finish before any render of that cast starts.
Verification bracket: before finishing, re-run every gate end to end, look at one frame of every artifact, and list each gate with its result.
Done when: every deliverable exists with its regeneration source, all gates pass, zero git commits were made, and your final summary lists created files + exact regeneration commands and says which assets are mocked sessions.
```

Notes

- The gates quote the skills' verified commands; if a flag looks unfamiliar,
  the skill bodies are the source of truth (`skills/*/SKILL.md`).
- Prerequisites: `brew install vhs asciinema agg gifsicle` (vhs pulls
  ttyd + ffmpeg). asciinema has no Windows build; VHS does. The storyboard
  path needs only `python3`, `agg`, and `ffmpeg` for video clips.
- Keep raw captures out of git (the prompt enforces `*.raw.cast` untracked
  until redacted).

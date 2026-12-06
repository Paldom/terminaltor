---
license: MIT
name: cast-storyboard
description: Builds an illustrative mocked terminal session (.cast) from a storyboard JSON - Claude Code-style agent session or plain shell, highlighted key lines, large type, nothing executed. Use when the user wants a demo of a skill or agent session, or a tutorial, explainer or marketing clip of a CLI - curated, noise-free, highlights only. Not for capturing commands as they run, or editing a .cast.
---

# cast-storyboard

Author a terminal session the way a tutorial needs it: a short storyboard JSON
says what the viewer sees — the prompt being typed, the two tool calls that
matter, the one result line that should stay bright — and the bundled compiler
turns it into an asciicast `.cast`. Nothing runs, so the clip is deterministic,
carries no machine state, and shows the highlights instead of a verbatim dump.

## When NOT to use

- The real output or timing is the point (a bug report, a benchmark) →
  `cast-record`.
- A scripted demo that runs real commands and stays in sync with the CLI →
  `tape-demo`.
- A `.cast` already exists and needs a GIF, MP4 or video clip → `cast-render`.
- Secrets or personal details in an existing recording → `cast-redact`.

Decision rule: the viewer should *understand* something (tutorial, explainer,
launch video, skill showcase) rather than *verify* something → this skill.
Demoing an AI agent or a skill is always this skill — never type `claude -p`
into a tape: headless mode prints one wall of text, costs a real run, and
shows none of the session.

## Workflow

1. **Get the truth first.** Run the real thing once, or read its real
   transcript, `--help` or SKILL.md. Every line in the storyboard must be
   something the tool really prints, shortened at most. A storyboard curates;
   it never invents a result, a number or a feature.
2. **Pick the look and the screen.** Claude Code-style session (`claude`,
   `prompt`, `tool`, `say`) or plain shell (`cmd`). Screen size sets type
   size — keep the default `72x18` for 16:9 video and READMEs; square and
   portrait sizes are in the reference. Fewer columns means larger type.
3. **Write the storyboard.** Start from
   `${CLAUDE_SKILL_DIR}/assets/claude-session.json` or `shell-session.json`.
   - One idea per step; 3–6 output lines per step, not the full log.
   - A number in `out` elides that many lines (`"out": ["Compiling", 38,
     "✔ Built"]` shows `… +38 lines`).
   - Wrap the one or two phrases the viewer must not miss in `**…**`: they
     turn accent-coloured and, once the block is complete, every other line
     in it fades to grey.
   - Mock anything personal: `~/acme-app` not a real home path, `example.com`
     hosts, invented names, obviously fake tokens.
4. **Compile and read the screens.**
   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/storyboard_cast.py" demo.json demo.cast --screens
   ```
   It prints a cue sheet (when each step starts) and, with `--screens`, the
   screen text after every step — read those as the viewer would. Errors are
   curation feedback: `… is 81 columns wide, max 72` or `block is 23 lines
   tall` means cut text, not widen the screen.
5. **Render** with `cast-render`: a README GIF via `agg --font-size 20`, or a
   clip for another video via its `render_clip.py` (exact canvas, constant
   frame rate, type fitted to the canvas).
6. **Keep the source.** Commit the storyboard next to the artifact; the cast
   and the renders regenerate from it byte for byte.

## Storyboard at a glance

```json
{
  "cols": 72, "rows": 18,
  "steps": [
    {"claude": "~/acme-app"},
    {"prompt": "ship the app to **staging**", "mark": "ask"},
    {"think": "Reading the skill", "secs": 1.0},
    {"tool": "Skill(acme-deploy)", "out": ["Loaded skill"]},
    {"tool": "Bash(acme deploy)", "out": ["Uploading", 12, "✔ **Live at https://staging.example.com**"]},
    {"say": "Staging is live at **https://staging.example.com**."}
  ]
}
```

| Step | Shows |
| --- | --- |
| `claude` | session header with a mock working directory |
| `prompt` | the user typing into the input box, then sending it |
| `think` | spinner with a label for `secs` |
| `tool` | `● Name(args)`, a beat, then its `out` lines under `⎿` |
| `say` | the assistant's reply, streamed word by word |
| `cmd` | a shell command typed at the prompt, then its `out` lines |
| `note` | an accent caption line (`▍ 1. Install`) for tutorial steps |
| `pause` / `clear` | hold the screen / start a fresh one |

Any step takes `"mark": "label"` — a cue marker `cast-render` can trim to
(`--select marker:ask..`). Full vocabulary, pacing and canvas sizes:
`references/storyboard-reference.md`.

## Output spec

- `<name>.json` storyboard and the `<name>.cast` compiled from it (asciicast
  v3, no timestamp, no env, no command in the header).
- Compiler exit 0; every block fits one screen; at most a handful of output
  lines per step with the key ones highlighted.
- Every on-screen line traceable to the real tool; no username, hostname,
  home path, real address or credential anywhere.
- Described as a mocked or illustrative session wherever it is published.

## Gotchas

- The compiler refuses text naming this machine's user, host or home
  directory. Replace it with a mock value; `--no-leak-check` is only for a
  false positive (a username that is also an ordinary word).
- Viewers read terminal output as evidence. Curating is fine; a fabricated
  success, speed or feature is not — storyboard what exists today.
- A trailing `pause` is ignored by agg; set the end hold at render time
  (`--last-frame-duration`, or `--hold` in `render_clip.py`).
- `**` and backticks are markup only where listed in the reference; raw ANSI
  escapes and other control characters are rejected.
- The look follows Claude Code's layout loosely (header, input box, `●` tool
  lines, spinner) and will drift from the real UI — good for illustration,
  not for documenting the UI itself.
- Run `--self-test` after editing the script: it replays the compiled cast
  through a small terminal model and checks the screen never corrupts.

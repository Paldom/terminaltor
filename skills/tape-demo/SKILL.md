---
license: MIT
name: tape-demo
description: Creates terminal demo GIFs/MP4s as code with VHS .tape scripts that run the real commands - simulated typing, large type, themed terminal, reproducible re-renders for READMEs and docs. Use when the user wants to make, script, or fix a terminal demo, demo gif, or CLI showcase from scratch. Not for demos of a skill or agent session, mocked tutorials, live capture, or existing recordings.
---

# tape-demo

Produce a reproducible scripted terminal demo: write a VHS `.tape` file that
describes the session (settings, typed commands, pauses), then render it to
GIF/MP4 with `vhs`. The tape is source code — commit it next to the artifact so
the demo regenerates the same way after every CLI change (reproducible given
the same tool versions, fonts, and environment). The commands really run, so
the demo cannot drift from the tool; the job is to make that real output
short, large and free of anything personal.

## When NOT to use

- Demoing an AI agent, a skill, or a Claude Code session → `cast-storyboard`.
  Never type `claude -p …` (or any agent CLI) into a tape: it prints one wall
  of text, costs a real run on every render, and shows none of the session.
- A tutorial or marketing clip where output must be cut to highlights and
  nothing may run → `cast-storyboard`.
- Capturing a **real** session's authentic output/timing → `cast-record`.
- Converting or restyling an existing `.cast` recording → `cast-render`.
- Removing secrets from a recording → `cast-redact`.
- Browser/GUI walkthroughs — VHS drives a terminal only.

Decision rule: no recording exists, the tool is a normal CLI, and its real
output is short enough to show (or can be trimmed by a pipe) → this skill.

## Workflow

1. **Plan the story as a highlight reel.** Pick 2–5 commands; run them once
   to learn the real output and timing. At the default type size the screen
   holds about 59 columns × 15 rows — every command's output must fit it.
   Add `Require <program>` lines for every binary the demo needs.
2. **Write the tape.** Start from `${CLAUDE_SKILL_DIR}/assets/demo-template.tape`
   (large type, 16:9, neutral theme) or `vhs new demo.tape`. Rules:
   - `Output demo.gif` (+ `Output demo.mp4` for both formats in one run).
   - All `Set` lines at the top: **any setting except `TypingSpeed` placed
     after a non-setting command is silently ignored.**
   - Type/act: `Type "cmd"`, `Enter`, `Sleep 500ms`, `Up`/`Down`, `Ctrl+C`,
     `Type@250ms "slow"` for per-command speed.
   - Variable-duration steps (installs, builds, network): use
     `Wait /pattern/` on expected output instead of guessing a `Sleep`.
     Default scope is the last line, default timeout 15s (`Set WaitTimeout 30s`
     to raise; `Wait+Screen /pattern/` matches the whole screen).
3. **Curate the output** (see below) until each step shows only what the
   viewer needs, with the key line standing out.
4. **Secrets and safety.** A tape is executable code — review every command
   before rendering, and run in a clean directory. `Hide` only stops frame
   capture; the command still runs and its values persist in the session, so
   use obviously fake values (`Env API_TOKEN "demo-token-123"`), never real
   credentials, even hidden.
5. **Validate, then render.**
   ```bash
   vhs validate demo.tape   # parse check, no execution
   vhs demo.tape            # renders every Output
   ```
6. **Check the artifact.** Look at a frame, not just the exit code: no path,
   username or hostname on screen, no output scrolled away. Keep README GIFs
   under GitHub's 10 MB image budget (shrink via `Set Framerate 10`, or
   gifsicle — see `cast-render`). Re-render after any tape edit.
7. **Optional CI regeneration:** `charmbracelet/vhs-action@v2` re-renders tapes
   in GitHub Actions so demos never drift from the CLI.

## Curate the output (highlights, not a dump)

All of this goes in the `Hide` … `Show` block, so the visible command stays
exactly what a user would type:

- **Trim:** prefer the tool's own `--quiet`/`--short` flags; otherwise shadow
  the command with a shell function that cuts its output:
  `acme() { command acme "$@" | head -n 6; }`
- **Highlight:** add `| grep --color=always -E 'Ready in|$'` to that function —
  the matching phrase turns bold red, every other line still prints.
- **Skip the boring part:** run slow or noisy setup (installs, builds, logins)
  hidden, then `clear` before `Show`.
- **Mock the machine:** `cd` into a throwaway directory named like the
  project (`cd "$(mktemp -d)" && mkdir acme-app && cd acme-app`), seed it
  with demo files, and keep VHS's own neutral `> ` prompt (`Set Shell "bash"`
  ignores personal shell config). Print no absolute paths.

If trimming needs more than a pipe — reordered output, a faded log, a session
that is not a plain CLI — stop and use `cast-storyboard`.

## Type size and canvas

| Use | Settings | Screen |
| --- | --- | --- |
| README / docs GIF (template default) | `FontSize 32`, `Width 1280`, `Height 720`, `Padding 32` | 59 × 15 |
| Segment in a 1080p video | `FontSize 46`, `Width 1920`, `Height 1080`, `Padding 48`, `Output demo.mp4` | 64 × 15 |

For video segments leave `WindowBar`, `Margin` and `BorderRadius` unset so the
clip is a plain full-bleed frame, and set the theme background to the host
scene's colour. VHS MP4s come out at 25 fps whatever `Set Framerate` says —
check with `ffprobe` and conform to the host timeline when needed:
`ffmpeg -i demo.mp4 -vf fps=30 -c:v libx264 -crf 18 -pix_fmt yuv420p -an demo.30.mp4`.

## Theming (templateable look & feel)

- **Neutral default:** `Set Theme "GitHub Dark"` (or "Dracula",
  "Catppuccin Mocha", … — `vhs themes` lists all ~348 bundled names).
- **Project brand:** inline JSON theme with your palette:
  ```
  Set Theme { "background": "#29283b", "foreground": "#b3b0d6", "black": "#535178", "red": "#ef6487", "green": "#5eca89", "yellow": "#fdd877", "blue": "#65aef7", "magenta": "#aa7ff0", "cyan": "#43c1be", "white": "#ffffff", "brightBlack": "#535178", "brightRed": "#ef6487", "brightGreen": "#5eca89", "brightYellow": "#fdd877", "brightBlue": "#65aef7", "brightMagenta": "#aa7ff0", "brightCyan": "#43c1be", "brightWhite": "#ffffff", "cursor": "#b3b0d6", "selection": "#3d3c58" }
  ```
- README hero chrome: `Set WindowBar Colorful`, `Set BorderRadius 8`,
  `Set Margin 20` + `Set MarginFill "#674EFF"`.

## Output spec

- `demo.tape` committed in the repo (reviewable diff), artifacts (`.gif`/`.mp4`)
  regenerated from it — never hand-edited.
- `vhs validate` passes; render succeeds; GIF within size budget.
- Type at `FontSize 32` or larger; every step's output fits one screen with
  the key line highlighted or last.
- No real credential, hostname, username or personal path appears in the tape
  or render.

## Gotchas

- VHS renders in a headless browser (ttyd + Chromium): `Set FontFamily` only
  works for **system-installed** fonts; missing fonts fall back and can break
  spacing. `brew install ttyd ffmpeg` are required alongside `vhs`.
- GIF is capped at 256 colors — rich themes dither. Prefer MP4 for color-heavy
  demos, or drop `Set Framerate` to 5–10 and post-optimize.
- Large type means a small screen: a command longer than ~55 characters wraps.
  Shorten it with an alias defined in the hidden setup rather than shrinking
  the font.
- `vhs record > cassette.tape` bootstraps a tape from your real keystrokes —
  fastest way to discover the command sequence; clean it up afterwards.
- Multiple `Output` lines render all formats in one run; `.txt`/`.ascii`
  outputs give golden files for CI diffing.
- Verified against VHS v0.10.0–v0.11.0 (v0.11.0 added `ScrollUp`/`ScrollDown`);
  geometry and frame-rate figures measured on v0.10.0.

Full verified command/setting reference: `references/tape-reference.md`.
Starter template: `assets/demo-template.tape`.

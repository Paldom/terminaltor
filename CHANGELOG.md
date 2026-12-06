# Changelog

All notable changes to this repository's skills are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning: [SemVer](https://semver.org) on the plugin manifest
(breaking skill-interface change → major, new skill → minor, fix → patch).

## [Unreleased]

## [0.3.0] - 2026-12-06

### Added
- `cast-storyboard`: illustrative mocked terminal sessions from a storyboard
  JSON, compiled to an asciicast by a bundled script — Claude Code-style
  session or plain shell, typed prompts, `**highlighted**` key lines with a
  spotlight that fades the rest, `… +N lines` elisions, caption notes and cue
  markers. Nothing is executed; over-wide lines, over-tall blocks and text
  naming the local user, host or home directory are compile errors.
- `cast-render`: `scripts/render_clip.py` exports a clip for another video's
  timeline — exact canvas (1920x1080, square, portrait), constant frame rate,
  type fitted to the canvas, padding in the theme's own background, verified
  with ffprobe.
- `cast-redact`: `--mock` replaces this machine's username and hostname, home
  paths, e-mail addresses and private IPs with demo values instead of
  redaction markers.

### Changed
- Large type is the default everywhere: `tape-demo`'s template is
  `FontSize 32` on 1280x720 (was 18 on 1200x600), `cast-record` records at
  80x20 (was 100x30), `cast-render` renders README GIFs at `--font-size 20`
  (was 16) and documents the pixel math behind it.
- `tape-demo` curates instead of dumping: hidden shell shims trim real output
  to the highlights and colour the key line; agent and skill sessions route
  to `cast-storyboard` rather than a tape that types `claude -p`.
- README demo regenerated from a storyboard (`docs/demo/demo.json`) in place
  of the VHS tape.
- Descriptions reworded so a demo of a skill or agent session routes to
  `cast-storyboard`; exclusions no longer reuse sibling trigger words.

### Fixed
- `cast-redact`: rules anchored on a word boundary (`KEY=value` assignments,
  bearer tokens) missed text directly after an ANSI escape — a bold or
  coloured secret scanned clean. Matching now runs on a copy with escape
  sequences blanked out, so styled output and coloured prompts are covered.

## [0.2.0] - 2026-08-31

### Added
- Adopted the current skillskit gate: executed trigger evals (`make evals`),
  a security scan over skill content and bundled scripts, ruff lint/format,
  README-shape validation, pre-commit hooks and a write-time lint hook.

### Changed
- `cast-render` and `cast-redact` descriptions rewritten after the new eval
  gate showed `cast-render` ranking last on three of its own trigger prompts,
  beaten by `tape-demo`: converting an existing recording is now stated up
  front and distinguished from scripting a demo from scratch. Rank-1 routing
  accuracy 80.0% -> 86.7%.

### Fixed
- `cast-redact`: the asciicast writer chose JSON separators with a conditional
  whose branches were identical, plus an unused loop variable and an unused
  unpacked value. Found by the new lint gate.


### Added
- `tape-demo`: scripted VHS `.tape` terminal demos rendered to GIF/MP4 —
  reproducible demo-as-code with theming (named or brand JSON), `Hide`/`Env`
  secret hygiene, `Wait`-based pacing, and a starter template.
- `cast-record`: real terminal-session capture to asciicast `.cast` with
  asciinema 3.x — headless/agent-driven or interactive, clean-environment
  checklist, v3/v2 format guidance.
- `cast-redact`: secret scrubbing for `.cast` files via a bundled
  scan/apply script that matches across event boundaries and header fields,
  with a built-in self-test and an explicit threat model.
- `cast-render`: `.cast` → themed GIF (agg + gifsicle) and MP4 (ffmpeg)
  with render-time trimming (`--select`), pacing, custom hex themes, and
  GitHub README embedding rules.
- `docs/setup-prompt.md`: paste-ready `/goal` that orchestrates the four
  skills into a record → redact → render pipeline.
- README walkthrough GIF (`docs/demo/demo.gif`) rendered from the committed
  `docs/demo/demo.tape` — the pipeline demoing itself, regenerable with
  `vhs docs/demo/demo.tape`.
- Repository scaffolded from the skills template.

---
license: MIT
name: cast-render
description: Converts an existing asciinema .cast recording into a themed GIF, MP4 or exact-size video clip via agg/ffmpeg - trim, speed, idle control, bigger text, a smaller gif file. Use when a recording exists and the user asks to convert, render, export, cut, speed up, shrink or embed it, or needs a segment for a video editor or Remotion. Not for scripting a demo, starting a capture, or screen recordings.
---

# cast-render

Turn an existing asciicast `.cast` recording into publishable artifacts: a
themed GIF (agg → gifsicle), an MP4 (ffmpeg), or a clip sized for another
video's timeline. All presentation decisions — type size, trim, speed, idle
caps, theme — happen at render time; the source cast is never modified.

## When NOT to use

- No recording exists and the goal is a scripted demo → `tape-demo`; an
  illustrative mocked session → `cast-storyboard`.
- Capturing a session in the first place → `cast-record`.
- Secrets/paths in the recording → `cast-redact` (and do it **before**
  rendering — ask/check if the cast was scanned).
- Generic video editing (screen recordings, mov files) — this consumes
  asciicast only.

## Workflow

1. **Precondition:** the cast is sanitized (`cast-redact --scan` exits clean)
   or contains nothing sensitive by construction (a `cast-storyboard` cast).
2. **Size the type before anything else.** agg draws `cols + 2` by `rows + 1`
   cells of `0.6 × 1.4` font-size px, so the cast's columns decide how large
   the type can be. Read the size with `head -1 demo.cast`:
   - ≤ 80 columns: render as is — `--font-size 20` gives a ~1000 px wide GIF
     that still reads at README width.
   - wider: the type will be small however it is rendered. Prefer
     re-authoring or re-recording at ~72×18; cropping with `--cols/--rows`
     cuts content and breaks full-screen TUIs.
3. **Render the GIF** (agg accepts asciicast v1, v2, and v3):
   ```bash
   agg --theme github-dark --font-size 20 --fps-cap 24 --idle-time-limit 2 demo.cast demo.gif
   ```
   - Pacing: `--speed 1.5` (playback multiplier), `--idle-time-limit N`
     (cap dead air, default 5s), `--last-frame-duration 3` (end hold).
   - Trim at render time: `--select 5..30s`, `--select 10%..90%`, or
     marker-based `--select marker:build..marker:test` (times are on the
     adjusted timeline, after idle/speed).
4. **Optimize the GIF:**
   ```bash
   gifsicle -O3 --lossy=80 --colors 128 demo.gif -o demo.opt.gif
   ```
   Report the final size; GitHub renders README images (incl. GIFs, which
   browsers autoplay/loop) up to the 10 MB image budget.
5. **Clip for another video** (a segment in an editor, Remotion, a deck):
   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/render_clip.py" demo.cast clip.mp4 --size 1920x1080 --fps 30
   ```
   The script fits the largest whole font size to the canvas, centres the
   terminal, pads with the theme's own background (no scaling blur, no seam),
   writes constant-frame-rate H.264 `yuv420p` with faststart, and verifies the
   result with ffprobe. It prints
   `OK clip.mp4 1920x1080 30fps 12.6s - 72x18 cells at 40px on #171b21` and
   warns when the type comes out small. Match `--size` and `--fps` to the
   host video. Options: `--theme`, `--hold N` (end hold, default 2 s),
   `--speed`, `--idle`, `--select marker:a..marker:b`, `--font-size` (smaller
   than fitted only — the frame is never scaled).
6. **Plain MP4 when asked** (docs, release notes — no fixed canvas needed):
   ```bash
   ffmpeg -i demo.gif -c:v libx264 -an -movflags +faststart -pix_fmt yuv420p \
     -vf "scale=trunc(iw/2)*2:trunc(ih/2)*2" demo.mp4
   ```
   `yuv420p` + even dimensions are required for broad player compatibility.
   Verify: `ffprobe -v error -select_streams v:0 -show_entries
   stream=codec_name,pix_fmt,width,height -of json demo.mp4` — expect h264,
   yuv420p, even dimensions.
7. **Embed guidance:**
   - GIF: plain `![demo](docs/demo.gif)` — autoplays inline.
   - MP4: upload as an attachment on github.com (drag into a README editor,
     issue, PR, or release) — renders as a click-to-play player. Limits:
     `.mp4`/`.mov`/`.webm`, 10 MB on free plans, 100 MB on paid.
   - Dark/light parity: render two GIFs with matching themes and serve via
     `<picture><source media="(prefers-color-scheme: dark)" …>` (officially
     supported on GitHub).
   - Git limits if committing artifacts: warning >50 MiB, block >100 MiB —
     never commit files that big; regenerate instead.

## Fitting a clip into a host video

- **Background:** there is no alpha channel. Make the terminal's background
  the host scene's colour with a custom theme (first hex value), or place the
  clip in a rounded card in the editor. Keying the background out afterwards
  leaves speckled edges.
- **Cuts:** render one clip per story beat with `--select` and markers
  (`cast-storyboard` writes them from `"mark"`), rather than cutting a long
  clip in the editor.
- **Holds:** `--hold` keeps the final frame up for a crossfade; a pause at
  the very end of the cast is not used.
- **Canvas:** landscape `1920x1080`, square `1080x1080`, portrait
  `1080x1920`. A cast authored at 72×18 fills landscape at 40 px; square and
  portrait want ~42 columns.

## Theming (templateable look & feel)

- **Neutral default:** `--theme github-dark`. Built-ins: asciinema, dracula
  (agg's default), github-dark, github-light, gruvbox-dark, kanagawa,
  kanagawa-dragon, kanagawa-light, monokai, nord, solarized-dark,
  solarized-light.
- **Project brand:** comma-separated hex values (no `#`):
  `--theme bg,fg,color0..color7[,color8..color15]`, e.g.
  `--theme 29283b,b3b0d6,535178,ef6487,5eca89,fdd877,65aef7,aa7ff0,43c1be,ffffff`.
  Same palette as a VHS JSON theme, flattened (tape-demo documents the VHS
  side of this contract). `render_clip.py --theme` takes the same values.

## Output spec

- Artifacts rendered from an unmodified, sanitized cast; GIF sizes reported
  against the 10 MB README budget.
- Type no smaller than 20 px in a README GIF and ~1/36 of the short side of a
  video canvas (30 px at 1080p); a smaller result is reported, not shipped
  silently.
- Clips: exact requested canvas and constant frame rate, H.264 `yuv420p`,
  faststart, no audio — the `OK …` line from `render_clip.py` is the proof.

## Gotchas

- agg embeds JetBrains Mono plus Noto emoji/CJK and Nerd Font symbols — no
  font installation needed; add custom fonts with `--font-dir`/`--font-family`.
- GIF is 256 colors/frame: rich palettes dither, and that quantization carries
  into any MP4 made from it. Terminal themes rarely show it; for true-color
  video of a colour-heavy TUI use a native MP4 render (`tape-demo`).
- `--select` ranges use the **adjusted** timeline (after `--idle-time-limit`
  and `--speed`) — trim after you've settled pacing.
- `--last-frame-duration` replaces whatever pause the cast ends with; it does
  not add to it.
- Markers (`m` events) enable semantic trims; add them at record or
  storyboard time.
- agg is the successor to the deprecated asciicast2gif. Verified against
  agg 1.9.0 and ffmpeg 8.0; install via prebuilt binaries/`brew install agg`/
  `cargo install --git https://github.com/asciinema/agg`.

Full flag list and source links: `references/render-reference.md`.

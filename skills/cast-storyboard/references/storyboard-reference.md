# Storyboard reference

Format compiled by `scripts/storyboard_cast.py`. Verified against asciinema
3.1.0 (asciicast v3) and agg 1.9.0.

**Contents:** [Top level](#top-level) · [Steps](#steps) · [Markup](#markup) ·
[Screen sizes](#screen-sizes) · [Pacing](#pacing) · [Markers](#markers) ·
[Compiler output](#compiler-output) · [Errors](#errors) · [The cast](#the-cast)

## Top level

| Key | Default | Meaning |
| --- | --- | --- |
| `steps` | required | list of step objects, played in order |
| `cols`, `rows` | `72`, `18` | screen size in cells (20–200 × 8–60); sets how large the type renders |
| `title` | none | stored in the cast header |
| `ps1` | `"$ "` | shell prompt for `cmd` steps — keep it neutral, never `user@host` |
| `accent` | theme yellow | `#RRGGBB` highlight colour, e.g. the project's brand colour |
| `typing` | `0.04` | average seconds per typed character |

Unknown keys are errors, at the top level and in steps.

## Steps

Each step is an object with exactly one kind key. `mark` is allowed on any
step; the other option keys only where listed.

| Kind | Value | Options | What appears |
| --- | --- | --- | --- |
| `claude` | working directory string (or `true`) | | `✻ Claude Code` header and the input box |
| `prompt` | text the user types | | typed into the input box, then sent; a turn starts and the spinner shows |
| `think` | spinner label (or `true`) | `secs` (1.2) | the spinner turns for `secs` |
| `tool` | `Name(args)` | `out`, `secs` (0.8) | grey `●` while it runs for `secs`, then green with `out` under `⎿` |
| `say` | string, or list of strings (one per line) | | assistant reply, word by word, wrapped to the screen |
| `cmd` | shell command | `out`, `secs` (0.6) | typed after `ps1`, then `out` line by line |
| `note` | caption text | | accent line `▍ text` — a step title, not terminal output |
| `pause` | seconds | | nothing changes for that long |
| `clear` | `true` | | empty screen; the session continues at the top |

`out` is a list. A string is one output line; an integer N is an elision,
shown as `… +N lines` (N ≥ 1) — put it where the real output was cut. A leading `✔`
or `✓` is drawn green, `✗` `✘` `✖` red.

A turn (spinner above the input box) runs from a `prompt` through the
following `think` / `tool` / `say` steps and ends at the first other step.
`prompt`, `think`, `tool` and `say` switch to the Claude look on their own;
`cmd` switches back to the shell. A session may start in the shell
(`{"cmd": "claude"}`) and continue with `{"claude": "~/acme-app"}`.

## Markup

| Where | Markup | Effect |
| --- | --- | --- |
| `prompt`, `cmd`, `out` lines, `say` | `**text**` | highlight: bold accent colour |
| `say` | `` `text` `` | inline code colour, backticks dropped |
| `out` lines | any line without `**` in a block that has one | fades to grey after a beat (the spotlight) |

There is no escape for a literal `**`. Markup never counts towards width.
Control characters (including raw ANSI escapes) are rejected.

## Screen sizes

agg draws `cols + 2` by `rows + 1` cells, each `0.6 × 1.4` font-size pixels.
Pick the screen for the destination; `cast-render`'s `render_clip.py` then
fits the largest whole font size to the canvas.

| Destination | Canvas | `cols` × `rows` | Font |
| --- | --- | --- | --- |
| 16:9 video, slides | 1920×1080 | 72 × 18 | 40 px |
| Square social | 1080×1080 | 42 × 18 | 40 px |
| Portrait short | 1080×1920 | 42 × 33 | 40 px |
| README GIF | 888×532 at `agg --font-size 20` | 72 × 18 | 20 px |

More columns or rows means smaller type: 100 × 30 on 1080p drops to 24 px,
which reads as a screen recording, not a title card.

## Pacing

Built-in beats: 0.4 s between typing and Enter, 0.7 s before the spotlight
fades a block and 0.8 s after it, 0.4–0.6 s after each step. Add `pause`
where the viewer must read; change speed globally at render time (`--speed`)
rather than per step. Renderers cap long pauses (`--idle-time-limit`, 2 s in
`cast-render`'s commands), and agg drops a trailing `pause` — the end hold is
a render option.

## Markers

`"mark": "label"` writes an asciicast marker event at the start of that step.
`cast-render` trims on them: `--select marker:deploy..` renders from that step
on, `--select marker:ask..marker:answer` one beat of the story. Labels match
by prefix, so keep them distinct.

## Compiler output

```
CUES (72x18, 10.6s)
    0.00s  claude ~/acme-app
    0.00s  prompt ship the app to **staging** and tell me the URL
    ...
WROTE demo.cast (136 events, 10.6s)
```

The cue sheet gives each step's start time on the unsped timeline — use it to
line up narration or cuts in the host video. `--screens` adds the screen text
after each step; `--check` validates without writing.

## Errors

All exit 2 with `ERROR: step N (kind): …`.

| Message | Fix |
| --- | --- |
| `… is W columns wide, max M` | shorten the line; widening the screen shrinks the type |
| `block is N lines tall but M fit` | keep the highlights, elide the rest with a number in `out`, or split the step |
| `unknown key(s)` / `needs exactly one of` | one kind per step; options only where listed |
| `storyboard names this machine` | replace the username, hostname or home path with a mock value |

## The cast

Asciicast v3: a header `{"version": 3, "term": {"cols", "rows", "type"}}`
(plus `title`), then `[interval, "o", text]` output events and
`[interval, "m", label]` markers, intervals in seconds since the previous
event. No timestamp, command or env is written. The same storyboard always
compiles to the same bytes. Convert for v2-only tools with
`asciinema convert -f asciicast-v2 demo.cast demo-v2.cast`.

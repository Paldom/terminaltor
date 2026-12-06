#!/usr/bin/env python3
"""Compile a storyboard JSON into a mocked terminal session (asciicast v3).

Nothing is executed: every character on screen comes from the storyboard, so
the cast is deterministic and carries no machine state. The compiler enforces
curation - a line wider than the screen or a block taller than it is an error,
never a wrap - and refuses text naming this machine's user, host or home.

Usage:
  storyboard_cast.py STORYBOARD.json OUT.cast   compile; prints the cue sheet
  storyboard_cast.py --check STORYBOARD.json    validate only, write nothing
  storyboard_cast.py --self-test

Step vocabulary: references/storyboard-reference.md.
Exit codes: 0 = ok, 2 = invalid storyboard or I/O error.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import socket
import sys
import unicodedata

CSI = "\x1b["
RESET = CSI + "0m"
BOLD = CSI + "1m"
DIM = CSI + "90m"  # bright black: a readable grey in every agg/VHS theme
GREEN = CSI + "32m"
RED = CSI + "31m"
CODE = CSI + "36m"
BRAND = CSI + "38;2;217;119;87m"  # the Claude Code orange
SPINNER = "✻✽✶✢·✢✶✽"
PROMPT = "\u276f"  # Claude Code's prompt glyph; escaped because it reads as ">"
JITTER = (0.6, 1.4, 0.8, 1.7, 0.7, 1.1, 0.9, 1.3)  # fixed, so equal input gives equal bytes

KINDS = ("claude", "prompt", "think", "tool", "say", "cmd", "note", "pause", "clear")
TURN = ("think", "tool", "say")  # steps that keep a Claude turn (and its spinner) running
OPTIONS = {"tool": {"out", "secs"}, "cmd": {"out", "secs"}, "think": {"secs"}}
TOP_KEYS = {"cols", "rows", "title", "ps1", "accent", "typing", "steps"}
# Usernames and hostnames that identify nobody or are ordinary words ("Mac" is a
# stock macOS hostname): authored text may use them freely.
GENERIC = {
    *("root", "user", "users", "demo", "admin", "runner", "ubuntu", "dev", "test", "example"),
    *("localhost", "local", "host", "home", "mac", "macbook", "laptop", "desktop", "server", "pc"),
}
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")  # C0, DEL and C1 (U+009B is a one-byte CSI)
SGR = re.compile(r"\x1b\[[0-9;]*m")


class StoryError(ValueError):
    pass


def width(text):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def plain(text, code=False):
    return re.sub(r"\*\*|`" if code else r"\*\*", "", text)


def paint(text, hl, base="", code=False):
    """ANSI-styled text: **spans** get `hl`; with code=True `spans` get CODE."""
    out, on_hl, on_code = [], False, False
    for tok in re.split(r"(\*\*|`)" if code else r"(\*\*)", text):
        if tok == "**":
            on_hl = not on_hl
        elif tok == "`" and code:
            on_code = not on_code
        elif tok:
            out.append((hl if on_hl else CODE if on_code else base) + tok + RESET)
    return "".join(out)


def wrap(text, limit, code=False):
    """Greedy word wrap on display width; markup is free and re-balanced per line."""
    lines, cur = [], ""
    for word in text.split():
        cand = f"{cur} {word}" if cur else word
        if cur and width(plain(cand, code)) > limit:
            lines.append(cur)
            cur = word
        else:
            cur = cand
    lines.append(cur)
    for mark in ("**", "`") if code else ("**",):
        for i in range(len(lines)):
            if lines[i].count(mark) % 2:
                lines[i] += mark
                if i + 1 < len(lines):
                    lines[i + 1] = mark + lines[i + 1]
    return lines


def kind_of(n, step):
    """The step's kind, after checking its shape."""
    if not isinstance(step, dict):
        raise StoryError(f"step {n}: must be an object")
    kinds = [k for k in KINDS if k in step]
    if len(kinds) != 1:
        raise StoryError(f"step {n}: needs exactly one of {', '.join(KINDS)}")
    kind = kinds[0]
    extra = set(step) - {kind, "mark"} - OPTIONS.get(kind, set())
    if extra:
        raise StoryError(f"step {n} ({kind}): unknown key(s) {sorted(extra)}")
    value, out = step[kind], step.get("out", [])
    texts = value if isinstance(value, list) else [value]
    if kind in ("prompt", "cmd", "note", "tool") and not (isinstance(value, str) and value):
        raise StoryError(f"step {n} ({kind}): value must be a non-empty string")
    if kind == "say" and not (texts and all(isinstance(t, str) for t in texts)):
        raise StoryError(f"step {n} (say): value must be a string or a list of strings")
    if kind in ("claude", "think") and not (value is True or (isinstance(value, str) and value)):
        raise StoryError(f"step {n} ({kind}): value must be a non-empty string or true")
    if kind == "clear" and value is not True:
        raise StoryError(f"step {n} (clear): value must be true")
    if not isinstance(out, list) or any(type(o) not in (str, int) for o in out):
        raise StoryError(f'step {n} ({kind}): "out" must be a list of strings and line counts')
    if any(type(o) is int and o < 1 for o in out):
        raise StoryError(f'step {n} ({kind}): a line count in "out" must be 1 or more')
    for secs in (step.get("secs", 0), value if kind == "pause" else 0):
        if isinstance(secs, bool) or not isinstance(secs, (int, float)) or not 0 <= secs <= 60:
            raise StoryError(f"step {n} ({kind}): durations are seconds between 0 and 60")
    if not isinstance(step.get("mark", ""), str):
        raise StoryError(f'step {n} ({kind}): "mark" must be a string')
    for text in [*texts, *out, step.get("mark", "")]:
        if isinstance(text, str) and CONTROL.search(text):
            raise StoryError(f"step {n} ({kind}): control characters are not allowed in text")
    return kind


class Compiler:
    """Turns steps into output events by redrawing content above a pinned footer
    (the shell prompt line, or the Claude Code input box with its spinner)."""

    def __init__(self, board):
        self.cols, self.rows = board.get("cols", 72), board.get("rows", 18)
        self.ps1 = board.get("ps1", "$ ")
        self.typing = board.get("typing", 0.04)
        accent = board.get("accent")
        if accent and not re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
            raise StoryError('"accent" must be a #RRGGBB colour')
        rgb = ";".join(str(int(accent[i : i + 2], 16)) for i in (1, 3, 5)) if accent else ""
        self.hl = BOLD + CSI + (f"38;2;{rgb}m" if accent else "33m")
        self.events, self.cues = [], []
        self.clock = self.wait = 0.0
        self.mode, self.busy, self.label, self.spin = "shell", False, "Thinking", 0
        self.typed = [""]  # prompt lines typed so far, markup kept
        self.footer, self.row, self.keys = [], 0, 0
        self.blank = True  # is the content above the footer empty or ending in a blank line?

    def emit(self, data, code="o"):
        delay = round(self.wait, 3)
        self.events.append([delay, code, data])
        self.clock, self.wait = round(self.clock + delay, 3), 0.0

    def build_footer(self):
        """(lines, cursor row within them, cursor column) for the current state."""
        if self.mode == "shell":
            if self.busy:
                return [], 0, 0
            line = DIM + self.ps1 + RESET + paint(self.typed[0], self.hl)
            return [line], 0, width(self.ps1 + plain(self.typed[0]))
        rule = DIM + "─" * self.cols + RESET
        lines = []
        if self.busy:
            glyph = SPINNER[self.spin % len(SPINNER)]
            hint = " (esc to interrupt)" if width(self.label) + 22 <= self.cols else ""
            lines += [f"{BRAND}{glyph} {self.label}…{RESET}{DIM}{hint}{RESET}", ""]
        lines.append(rule)
        for i, text in enumerate(self.typed):
            lines.append((f"{DIM}{PROMPT} {RESET}" if i == 0 else "  ") + paint(text, self.hl))
        return [*lines, rule], len(lines) - 1, 2 + width(plain(self.typed[-1]))

    def put(self, lines=(), redo=0):
        """Replace the last `redo` content lines and the footer with `lines` + a fresh footer."""
        up = self.row + redo
        out = (f"{CSI}{up}A" if up else "") + "\r" + CSI + "J"
        out += "".join(line + "\r\n" for line in lines)
        if lines:
            self.blank = lines[-1] == ""
        self.footer, self.row, col = self.build_footer()
        for line in (*lines, *self.footer):  # a wrapped line would break every later cursor move
            self.fit(line, self.cols)
        if self.footer:
            back = len(self.footer) - 1 - self.row
            out += "\r\n".join(self.footer) + (f"{CSI}{back}A" if back else "") + f"{CSI}{col + 1}G"
        self.emit(out)

    def fit(self, text, limit):
        text = SGR.sub("", text)
        if width(text) > limit:
            raise StoryError(
                f"{text[:24]!r}… is {width(text)} columns wide, max {limit} - shorten it "
                "(a wider screen means smaller type)"
            )

    def fit_block(self, n):
        """Refuse a block of `n` content lines that cannot share the screen with the footer."""
        room = self.rows - max(1, len(self.build_footer()[0]))
        if n > room:
            raise StoryError(
                f"block is {n} lines tall but {room} fit on a {self.rows}-row screen - "
                'keep the highlights and elide the rest with a number in "out"'
            )

    def idle(self, secs):
        """Let `secs` pass; during a Claude turn the spinner keeps turning."""
        if self.mode == "claude" and self.busy:
            for _ in range(round(secs / 0.12)):
                self.wait += 0.12
                self.spin += 1
                self.put()
        else:
            self.wait += secs

    def type(self, lines):
        """Type `lines` into the prompt key by key; the box grows a row per extra line."""
        for n, line in enumerate(lines):
            if n:
                self.typed.append("")
                self.put()
            on = False
            for tok in re.split(r"(\*\*)", line):
                if tok == "**":
                    on = not on
                    self.typed[-1] += tok
                for ch in tok if tok != "**" else "":
                    self.keys += 1
                    self.wait += self.typing * JITTER[self.keys % len(JITTER)]
                    self.typed[-1] += ch
                    self.emit(self.hl + ch + RESET if on else ch)
        self.wait += 0.4  # a beat before Enter

    def body(self, out, first, rest, spot=False):
        """Styled output lines. Strings are text, a number N elides N lines; with
        spot=True every line without a **highlight** fades to grey."""
        lines = []
        for i, item in enumerate(out):
            pre = first if i == 0 else rest
            if isinstance(item, int):
                lines.append(pre + f"{DIM}… +{item} lines{RESET}")
                continue
            self.fit(pre + plain(item), self.cols)
            if spot and "**" not in item:
                lines.append(pre + DIM + item + RESET)
                continue
            lead, glyph, tail = re.match(r"(\s*)([✔✓✗✘✖]?)(.*)", item).groups()
            colour = GREEN if glyph in "✔✓" else RED
            lines.append(
                pre + lead + (colour + glyph + RESET if glyph else "") + paint(tail, self.hl)
            )
        return lines

    def spotlight(self, out):
        """True when `out` has both highlighted and plain lines, i.e. something to fade."""
        marked = ["**" in o for o in out if isinstance(o, str)]
        return any(marked) and not all(marked)

    def turn(self, label="Working"):
        """Enter (or stay in) a Claude turn."""
        self.mode = "claude"
        if not self.busy:
            self.busy, self.label = True, label

    def step_claude(self, step):
        cwd = step["claude"] if isinstance(step["claude"], str) else "~/project"
        self.mode = "claude"
        self.put([f"{BRAND}✻{RESET} {BOLD}Claude Code{RESET}", f"  {DIM}{cwd}{RESET}", ""])

    def step_prompt(self, step):
        lines = wrap(step["prompt"], self.cols - 2)
        for line in lines:
            self.fit(plain(line), self.cols - 2)
        if self.mode != "claude":
            self.mode = "claude"
            self.put()
        self.fit_block(len(lines) + 3)  # the sent prompt, a blank, and the two spinner rows
        self.type(lines)
        said = [
            (PROMPT + " " if i == 0 else "  ") + paint(t, self.hl, BOLD)
            for i, t in enumerate(lines)
        ]
        self.typed, self.busy, self.label = [""], True, "Thinking"
        self.put([*said, ""])

    def step_think(self, step):
        self.turn()
        if isinstance(step["think"], str):
            self.label = step["think"]
        self.put()
        self.idle(step.get("secs", 1.2))
        self.label = "Working"

    def step_tool(self, step):
        name, paren, args = step["tool"].partition("(")
        self.fit("● " + step["tool"], self.cols)
        out = step.get("out", [])
        self.turn()
        self.fit_block(len(out) + 2)
        head = f" {BOLD}{name}{RESET}{paren}{args}"
        self.put([f"{DIM}●{RESET}{head}", ""])
        self.idle(step.get("secs", 0.8))
        done = f"{GREEN}●{RESET}{head}"
        self.put([done, *self.body(out, f"  {DIM}⎿{RESET}  ", "     "), ""], redo=2)
        if self.spotlight(out):
            self.idle(0.7)
            faded = self.body(out, f"  {DIM}⎿{RESET}  ", "     ", spot=True)
            self.put([done, *faded, ""], redo=len(out) + 2)
            self.idle(0.8)  # time to read the line left bright
        self.idle(0.4)

    def step_say(self, step):
        paras = step["say"] if isinstance(step["say"], list) else [step["say"]]
        lines = [line for para in paras for line in wrap(para, self.cols - 2, code=True)]
        for line in lines:
            self.fit(plain(line, code=True), self.cols - 2)
        self.turn()
        self.fit_block(len(lines) + 1)
        for n, line in enumerate(lines):
            words = line.split(" ")
            for k in range(len(words)):
                self.wait += 0.045
                shown = paint(" ".join(words[: k + 1]), self.hl, code=True)
                # the line under construction and the blank below it are redrawn per word
                self.put([("● " if n == 0 else "  ") + shown, ""], redo=2 if k else min(n, 1))
        self.idle(0.6)

    def step_cmd(self, step):
        cmd, out = step["cmd"], step.get("out", [])
        self.fit(self.ps1 + plain(cmd), self.cols)
        if self.mode != "shell":
            self.mode = "shell"
            self.put()
        self.fit_block(len(out) + 1)
        self.type([cmd])
        self.typed, self.busy = [""], True
        self.put([DIM + self.ps1 + RESET + paint(cmd, self.hl)])
        self.wait += step.get("secs", 0.6)
        for line in self.body(out, "", ""):
            self.put([line])
            self.wait += 0.04
        if self.spotlight(out):
            self.wait += 0.7
            self.put(self.body(out, "", "", spot=True), redo=len(out))
            self.wait += 0.8  # time to read the line left bright
        self.busy = False
        self.put()
        self.wait += 0.4

    def step_note(self, step):
        self.fit("▍ " + plain(step["note"]), self.cols)
        gap = [] if self.blank else [""]
        self.put([*gap, self.hl + "▍ " + plain(step["note"]) + RESET, ""])
        self.wait += 0.6

    def step_pause(self, step):
        self.wait += step["pause"]

    def step_clear(self, _step):
        self.emit(CSI + "2J" + CSI + "H")
        self.row, self.blank = 0, True
        self.put()

    def run(self, steps):
        kinds = [kind_of(n, step) for n, step in enumerate(steps, 1)]
        self.mode = "shell" if kinds[0] in ("cmd", "note", "pause", "clear") else "claude"
        if kinds[0] != "claude":
            self.put()
        for n, (kind, step) in enumerate(zip(kinds, steps, strict=True), 1):
            if self.busy and kind not in TURN:  # the turn is over: drop the spinner
                self.busy = False
                self.put()
            value = step[kind]
            summary = " / ".join(value) if isinstance(value, list) else str(value)
            start = round(self.clock + self.wait, 2)
            if "mark" in step:
                self.emit(step["mark"], "m")
            try:
                getattr(self, "step_" + kind)(step)
            except StoryError as e:
                raise StoryError(f"step {n} ({kind}): {e}") from None
            self.cues.append((start, kind, summary, len(self.events)))
        if self.busy or self.wait:  # close the turn and keep a trailing pause in the cast
            self.busy = False
            self.put()


def compile_board(board):
    """(header, events, cues) for a storyboard dict."""
    if (
        not isinstance(board, dict)
        or not isinstance(board.get("steps"), list)
        or not board["steps"]
    ):
        raise StoryError('storyboard must be an object with a non-empty "steps" list')
    if set(board) - TOP_KEYS:
        raise StoryError(f"unknown top-level key(s) {sorted(set(board) - TOP_KEYS)}")
    types = {"cols": int, "rows": int, "typing": (int, float), "ps1": str, "title": str}
    for key, want in {**types, "accent": str}.items():
        value = board.get(key, want[0]() if isinstance(want, tuple) else want())
        if isinstance(value, bool) or not isinstance(value, want):
            raise StoryError(f'"{key}" has the wrong type')
        if isinstance(value, str) and CONTROL.search(value):
            raise StoryError(f'"{key}": control characters are not allowed')
    if not 0 <= board.get("typing", 0) <= 1:
        raise StoryError('"typing" is seconds per character, between 0 and 1')
    c = Compiler(board)
    if not (20 <= c.cols <= 200 and 8 <= c.rows <= 60):
        raise StoryError("cols must be 20-200 and rows 8-60")
    c.run(board["steps"])
    header = {"version": 3, "term": {"cols": c.cols, "rows": c.rows, "type": "xterm-256color"}}
    if board.get("title"):
        header["title"] = board["title"]
    return header, c.events, c.cues


def local_identity():
    try:
        user = getpass.getuser()
    except (KeyError, OSError, ImportError):
        user = ""
    return user, socket.gethostname().split(".")[0], os.path.expanduser("~")


def leaks(text, user, host, home):
    """Labels (never values) of machine identity found in `text`."""
    found = []
    for label, needle in (("home directory", home), ("username", user), ("hostname", host)):
        word = rf"(?<![A-Za-z0-9]){re.escape(needle)}(?![A-Za-z0-9])"
        if len(needle) >= 3 and needle.lower() not in GENERIC and re.search(word, text, re.I):
            found.append(label)
    if re.search(r"(?<![\w.-])/(?:Users|home)/(?!demo\b)[\w.-]+", text):
        found.append("absolute home path (write ~/project or /home/demo)")
    return found


def replay(events, cols, rows):
    """Tiny VT covering only what the compiler emits: yields the screen (row
    strings) after each event. Backs --screens and the self-test."""
    grid = [[" "] * cols for _ in range(rows)]
    r = c = 0

    def newline():
        nonlocal r
        if r == rows - 1:
            grid.pop(0)
            grid.append([" "] * cols)
        else:
            r += 1

    for _delay, code, data in events:
        for tok in re.findall(r"\x1b\[[0-9;]*[A-Za-z]|.", data, re.S) if code == "o" else ():
            arg, final = tok[2:-1], tok[-1]
            if tok == "\r":
                c = 0
            elif tok == "\n":
                newline()
            elif tok[0] != "\x1b":
                if c >= cols:  # deferred wrap
                    c = 0
                    newline()
                grid[r][c] = tok
                grid[r][c + 1 : c + width(tok)] = [""] * (width(tok) - 1)
                c += width(tok)
            elif final == "A":
                r = max(0, r - int(arg or 1))
            elif final == "G":
                c = int(arg or 1) - 1
            elif final == "H":
                r = c = 0
            elif final == "J" and arg == "2":
                grid = [[" "] * cols for _ in range(rows)]
            elif final == "J":
                grid[r][c:] = [" "] * (cols - c)
                grid[r + 1 :] = [[" "] * cols for _ in range(rows - r - 1)]
        yield ["".join(row).rstrip() for row in grid]


def self_test():
    board = {
        "cols": 60,
        "rows": 16,
        "steps": [
            {"cmd": "acme **--version**", "out": ["acme 2.1.0"]},
            {"cmd": "acme build", "out": ["compiling", 40, "✔ **built** in 2s"], "mark": "build"},
            {"clear": True},
            {"claude": "~/acme"},
            {"prompt": "make a demo gif of acme init, and keep it short enough to **loop**"},
            {"think": "Reading the skill", "secs": 0.5},
            {"tool": "Skill(tape-demo)", "out": ["Loaded skill"]},
            {"tool": "Bash(vhs demo.tape)", "out": ["Rendering", 12, "**Output demo.gif**"]},
            {"say": ["Rendered **demo.gif** from `demo.tape`.", "Regenerate it with vhs."]},
            {"note": "The tape is the source"},
            {"pause": 1.5},
        ],
    }
    header, events, cues = compile_board(board)
    assert compile_board(board)[1] == events, "compile is not deterministic"
    assert header["term"] == {"cols": 60, "rows": 16, "type": "xterm-256color"}
    assert all(d >= 0 and code in "om" and isinstance(s, str) for d, code, s in events)
    assert [e[2] for e in events if e[1] == "m"] == ["build"], "marker missing"
    assert len(cues) == len(board["steps"]) and cues[-1][1] == "pause"
    assert abs(sum(e[0] for e in events) - cues[-1][0] - 1.5) < 0.01, "trailing pause lost"

    screens = list(replay(events, 60, 16))
    rule, text = "─" * 60, "\n".join(screens[-1])
    # Cursor arithmetic gone wrong shows up as a duplicated or orphaned box edge.
    assert all(s.count(rule) in (0, 2) for s in screens), "input box corrupted mid-session"
    final = [row for row in screens[-1] if row]
    assert final[-3:] == [rule, PROMPT, rule], (
        f"session must end on an idle input box: {final[-3:]}"
    )
    typed = [PROMPT + " make a demo gif of acme init, and keep it short enough to", "  loop"]
    assert any(s[:5] == ["✻ Claude Code", "  ~/acme", "", *typed] for s in screens), "no transcript"
    for want in (
        "● Skill(tape-demo)",
        "  ⎿  Rendering",
        "     … +12 lines",
        "     Output demo.gif",
        "● Rendered demo.gif from demo.tape.",
        "▍ The tape is the source",
    ):
        assert want in screens[-1], f"final screen lacks {want!r}:\n{text}"
    assert "esc to interrupt" not in text, "spinner left on the final screen"
    assert any("Reading the skill… (esc to interrupt)" in "\n".join(s) for s in screens)
    shell = next(s for s in screens if any(row.startswith("✔ built") for row in s))
    assert shell[:5] == [
        "$ acme --version",
        "acme 2.1.0",
        "$ acme build",
        "compiling",
        "… +40 lines",
    ]

    for bad, why in (
        ({"steps": [{"cmd": "x" * 80}]}, "columns wide"),
        ({"steps": [{"cmd": "ls", "out": ["line"] * 30}]}, "lines tall"),
        ({"steps": [{"cmd": "ls", "typo": 1}]}, "unknown key"),
        ({"steps": [{"say": "a", "cmd": "b"}]}, "exactly one"),
        ({"steps": [{"cmd": "echo \x1b[31m"}]}, "control characters"),
        ({"cols": "72", "steps": [{"cmd": "ls"}]}, "wrong type"),
        ({"accent": 5, "steps": [{"cmd": "ls"}]}, "wrong type"),
        ({"typing": -0.5, "steps": [{"cmd": "ls"}]}, "between 0 and 1"),
        ({"steps": [{"think": [1, 2]}]}, "non-empty string or true"),
        ({"steps": [{"cmd": "ls", "out": ["a", 0]}]}, "1 or more"),
        ({"steps": [{"cmd": "echo \u009b2J"}]}, "control characters"),
        ({"cols": 42, "steps": [{"think": "Reading every page of the deploy skill docs"}]}, "wide"),
        ({"cols": 20, "steps": [{"claude": "~/" + "x" * 30}]}, "columns wide"),
        ({"cols": 20, "steps": [{"cmd": "ls", "out": ["a", 10**12, "**b**"]}]}, "columns wide"),
        ({"cols": 30, "rows": 8, "steps": [{"prompt": " ".join(["w" * 28] * 4)}]}, "lines tall"),
        ({"steps": [{"prompt": "word " * 200}]}, "lines tall"),
    ):
        try:
            compile_board(bad)
        except StoryError as e:
            assert why in str(e), f"wrong error for {bad}: {e}"
        else:
            raise AssertionError(f"accepted invalid storyboard {bad}")

    # Narrow screens: the spinner hint is dropped rather than wrapped, and a tool's
    # first output line gets the same width budget as the rest (cols - 5).
    small = {
        "cols": 20,
        "rows": 12,
        "steps": [{"prompt": "hi"}, {"tool": "Run(x)", "out": ["a" * 15]}],
    }
    narrow = list(replay(compile_board(small)[1], 20, 12))
    assert all(s.count("─" * 20) in (0, 2) for s in narrow), "narrow screen corrupted"
    assert any("Thinking…" in row and "esc" not in row for s in narrow for row in s)
    compile_board({"rows": 8, "steps": [{"cmd": "ls", "out": ["1", "2", "3", "4", "5", "6"]}]})

    me = ("alice", "alices-mbp", "/Users/alice")
    assert leaks("cd ~/acme && ls /home/demo", *me) == []
    assert leaks("ssh Alice@alices-mbp", *me) == ["username", "hostname"]
    assert len(leaks("ls /Users/alice/acme", *me)) == 3 and leaks("cat /home/bob/x", *me)
    assert leaks("malice in wonderland", *me) == [], "matched inside a longer word"
    assert leaks("see https://example.com/home/index.html", *me) == [], "URL taken for a path"
    print("self-test OK")


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("storyboard", nargs="?", help="storyboard JSON")
    p.add_argument("output", nargs="?", help="destination .cast")
    p.add_argument("--check", action="store_true", help="validate only; write nothing")
    p.add_argument("--screens", action="store_true", help="print the screen text after each step")
    p.add_argument(
        "--no-leak-check",
        action="store_true",
        help="allow text that matches this machine's user/host/home (false positives only)",
    )
    p.add_argument("--self-test", action="store_true", help="run the built-in verification suite")
    args = p.parse_args()
    if args.self_test:
        self_test()
        return 0
    if not args.storyboard or not (args.check or args.output):
        p.error("usage: STORYBOARD.json OUT.cast, or --check STORYBOARD.json")

    with open(args.storyboard, encoding="utf-8") as f:
        raw = f.read()
    board = json.loads(raw)
    header, events, cues = compile_board(board)
    found = [] if args.no_leak_check else leaks(raw, *local_identity())
    if found:
        raise StoryError(f"storyboard names this machine - mock it: {'; '.join(found)}")

    cols, rows = header["term"]["cols"], header["term"]["rows"]
    total = sum(e[0] for e in events)
    print(f"CUES ({cols}x{rows}, {total:.1f}s)")
    for at, kind, summary, _end in cues:
        print(f"{at:8.2f}s  {kind:<6} {summary[:60]}")
    if args.screens:
        screens = list(replay(events, cols, rows))
        for n, (at, kind, _summary, end) in enumerate(cues, 1):
            last = len(events) if n == len(cues) else end
            print(f"--- screen after step {n} ({kind}, from {at:.2f}s) " + "-" * 20)
            print("\n".join(screens[last - 1]).rstrip())
    if args.check:
        print("OK (nothing written)")
        return 0
    cast = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in (header, *events))
    data = cast.encode("utf-8")  # fails here, before the file exists, on unencodable text
    with open(args.output, "wb") as f:
        f.write(data)
    print(f"WROTE {args.output} ({len(events)} events, {total:.1f}s)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as e:  # StoryError and JSONDecodeError are ValueErrors
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)

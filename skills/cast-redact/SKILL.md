---
license: MIT
name: cast-redact
description: Scans an asciicast .cast recording for leaked secrets, API keys, tokens and removes them before publishing, swapping usernames, hostnames and paths for mock values - even when split across events or in headers. Use when the user wants to remove, redact, sanitize, scrub, mask or anonymize sensitive or personal output in a terminal recording. Not for .env files or a recording's length or look.
---

# cast-redact

Remove sensitive data from an asciicast `.cast` recording before it is
rendered, committed, or shared. Upstream asciinema has no redact command (its
official answer is "edit the NDJSON yourself"), and naive `sed` misses the
worst case: a secret typed during recording echoes **one character per
event**, so no single line contains it. The bundled script matches patterns on
the joined per-channel stream, scrubs header fields too, and verifies its own
output. Secrets become `[REDACTED:<rule>]`; with `--mock`, personal and
machine details become believable demo values (`demo@demo-host`,
`/Users/demo`) so the recording still reads like a terminal.

## Threat model (be honest about it)

- **Catches:** known secret shapes (GitHub/AWS/Stripe/Slack/Google tokens,
  JWTs, private-key blocks, `KEY=value` assignments), user-supplied regexes,
  known literal values, home-directory paths, and with `--mock` this
  machine's username and hostname, e-mail addresses and private IPs —
  including matches split across
  events, hidden in cleared/backspaced output, or sitting in the header's
  `command`/`title`/`env` fields.
- **Does not catch:** secrets with no recognizable shape that you don't
  declare, and secrets whose characters are interleaved with ANSI/OSC control
  sequences or cursor-movement rewrites (styled TUI output can break a token
  across escape codes). Text that merely follows an escape — a coloured
  prompt — is matched. A clean scan means "no configured rule matches" —
  it is not proof the file is safe. Pattern-based best effort, not magic.
- **Non-negotiable:** a real credential that was recorded is compromised no
  matter how well it is scrubbed — rotate it.

## When NOT to use

- Secrets in source files (`.env`, configs) — that's not a recording.
- Trimming, speeding up, or restyling a cast → `cast-render`.
- Preventing leaks at capture time (clean env, fake values) → `cast-record`.
- PDFs, images, videos — this operates on asciicast NDJSON only.

## Workflow

Never load the raw cast into the model context (that re-leaks the secret to
logs/telemetry). Work through the script; it prints rule names, counts, and
line numbers — never payloads.

1. **Scan** (read-only; exit 1 = findings, 0 = clean):
   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/redact_cast.py" --scan demo.cast
   ```
2. **Extend the rules when needed:**
   - `--mock` — mock everything that identifies the person or machine: this
     computer's username → `demo` and hostname → `demo-host` (looked up
     locally, whole words, any case, never printed), home paths →
     `/Users/demo` / `/home/demo`, e-mails → `user@example.com`, private IPs
     → `192.0.2.10`. Run it on the machine that made the recording. Use it
     for anything headed to a tutorial, README or video.
   - `--paths` — the home-path part of `--mock` alone.
   - `--pattern 'REGEX'` or `--pattern 'REGEX=>replacement'` — extra shapes
     (hostnames, internal domains). Regexes only; never a literal secret on
     the command line (argv leaks into shell history and process lists).
   - `--replace-file secrets.map` — known literal values, one
     `literal=>replacement` per line; keep this file **gitignored**.
   - `--drop-input` — delete all input (`"i"`) events outright.
3. **Apply to a NEW file** (the source is never modified; the script re-scans
   its own output and fails if anything survived):
   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/redact_cast.py" demo.cast demo.redacted.cast --mock
   ```
4. **Verify + publish path.** Confirm `--scan demo.redacted.cast` exits 0,
   and for known literals verify independently of the script's own scanner
   (locally, e.g. `grep -qF <literal> demo.redacted.cast` — never in shared
   logs). Spot-check with `asciinema play demo.redacted.cast`, then render via
   `cast-render`. Keep the raw cast out of git (`git check-ignore` to confirm);
   commit only the sanitized one.
5. **Rotate** any real credential that appeared, and say so explicitly.

## Output spec

- `*.redacted.cast`: valid asciicast (same version, event count, and timing
  as the source — except `--drop-input`, which removes input events while
  carrying their v3 intervals forward so cumulative timing is preserved),
  zero remaining rule matches; secrets shown as `[REDACTED:<rule>]`, identity
  (with `--mock`) as demo values.
- The original file untouched; scan output contains no secret text.

## Gotchas

- Split-across-events is the norm, not the edge case — every echoed keystroke
  is its own event. That's why `sed` per line is not enough and why the script
  joins each channel before matching.
- The header is a leak surface: `-c` command strings, titles, and captured env
  values are scrubbed too (a token passed as a CLI argument lands there).
- Replacement changes text width, so cursor-positioned TUI output may look
  slightly off at the redacted spot — cosmetic; timing is untouched.
- `--mock` only knows the identity of the machine it runs on. A cast recorded
  elsewhere, a colleague's name, a public IP, an internal domain or a project
  codename needs `--pattern 'REGEX=>mock-value'` or a replace-file. A username
  that is also a common word gets mocked wherever that word appears — check
  the `local-username` count in the scan. Names under 3 characters and
  ordinary-word hostnames (`Mac`, `server`) are only replaced in `user@host`
  form; `root`, `user`, `localhost` and the like are left alone.
- A 4-part number starting `10.` is read as a private IP, so a version such
  as `10.11.6.2` becomes `192.0.2.10`; package specs (`lodash@4.17.21`) and
  `git@host:path` remotes are not treated as e-mail addresses.
- A `[REDACTED:…]` marker in a tutorial clip is a sign the take is wrong:
  re-record with fake credentials (`cast-record`) or storyboard the session
  (`cast-storyboard`) instead of publishing a patched recording.
- Works on asciicast v2 and v3 (v1 unsupported: convert first with
  `asciinema convert`). Unknown event codes pass through untouched.
- `--self-test` runs the built-in verification suite (split-event, header,
  path, idempotency cases) — run it after modifying the script.
- Prevention beats cure: if the redacted artifact still feels risky,
  re-record with `cast-record` hygiene (fake values, clean HOME).

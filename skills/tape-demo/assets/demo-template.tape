# Starter tape: large tutorial type on a 16:9 canvas (59 x 15 cells), neutral theme.
# Render: vhs demo.tape   Validate first: vhs validate demo.tape
Output demo.gif
# Output demo.mp4        # uncomment for a video too

Require echo

Set Shell "bash"
Set FontSize 32
Set Width 1280
Set Height 720
Set Padding 32
Set Theme "GitHub Dark"
Set TypingSpeed 50ms
Set Framerate 24

# --- hidden setup: runs but is not rendered; fake values only ---
# Work in a throwaway directory named like the project, and shadow noisy
# commands so only the highlights print, e.g.:
#   acme() { command acme "$@" | head -n 6 | grep --color=always -E 'Ready in|$'; }
Hide
Type `cd "$(mktemp -d)" && mkdir acme-app && cd acme-app && clear`
Enter
Show

Type "echo 'hello from terminaltor'"
Sleep 300ms
Enter
Sleep 2s

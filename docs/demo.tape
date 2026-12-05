# Record the README demo GIF with vhs (https://github.com/charmbracelet/vhs):
#   brew install vhs   # or: go install github.com/charmbracelet/vhs@latest
#   vhs docs/demo.tape  -> writes docs/demo.gif
Output docs/demo.gif
Set FontSize 16
Set Width 1200
Set Height 700
Set Theme "Catppuccin Latte"
Set TypingSpeed 40ms

Type "pip install contradiction-miner"
Sleep 500ms
Enter
Sleep 2s
Type "contradiction-miner demo -o cm-demo"
Sleep 500ms
Enter
Sleep 3s
Type "head -40 cm-demo/tensions.md"
Enter
Sleep 4s
Type "contradiction-miner serve cm-demo --open"
Enter
Sleep 3s

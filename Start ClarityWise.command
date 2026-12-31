#!/bin/zsh
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/Library/TeX/texbin:/usr/local/bin:$PATH"
exec python3 -B editor.py --port 18766 --open

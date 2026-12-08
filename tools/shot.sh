#!/usr/bin/env bash
# Opens gvsd-app (tools/start.sh, with its CLI), visits the given views and mounts one sheet of captures:
#   bash tools/shot.sh <out.png> [preparacion|repos|buzon|mensajes|detalle]...   (default: preparacion repos mensajes detalle)
#   SHEET_SCALE=1 bash tools/shot.sh ...                              full size (see tools/sheet.sh)
#   SHOT_UPDATE=1 bash tools/shot.sh ...                              downloads the newest CI binary first
# Read-only: it only clicks tabs and the first row of Mensajes, never an action button.
# Runs under X11 (xdotool cannot drive Wayland windows); needs xdotool, spectacle and ffmpeg. Closes the app at the end.
set -euo pipefail

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
out=${1:?usage: shot.sh <out.png> [view]...}
shift
views=("$@")
[ ${#views[@]} -gt 0 ] || views=(preparacion repos mensajes detalle)

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

close_app() { xdotool search --name '^GVSDealer$' 2>/dev/null | while read -r w; do xdotool windowclose "$w"; done || true; }
close_app
args=()
[ "${SHOT_UPDATE:-0}" = 1 ] && args=(--update)
setsid nohup env -u WAYLAND_DISPLAY bash "$repo/tools/start.sh" "${args[@]}" >"$tmp/app.log" 2>&1 </dev/null &
disown

win=""
for _ in $(seq 60); do
    win=$(xdotool search --name '^GVSDealer$' 2>/dev/null | head -1) && [ -n "$win" ] && break
    sleep 2
done
if [ -z "$win" ]; then
    echo "shot: the window did not open; app log:" >&2
    cat "$tmp/app.log" >&2
    exit 1
fi
sleep 4 # first load of the CLI

click() { xdotool windowactivate --sync "$win" mousemove --window "$win" "$1" "$2" click 1; sleep 3; }
shots=()
i=0
for v in "${views[@]}"; do
    case $v in
        preparacion) click 70 28 ;;
        repos) click 169 28 ;;
        buzon) click 243 28 ;;
        mensajes) click 330 28 ;;
        detalle) click 330 28 && click 400 240 ;; # first row of Mensajes
        *) echo "shot: unknown view '$v' (preparacion, repos, buzon, mensajes, detalle)" >&2; close_app; exit 2 ;;
    esac
    f="$tmp/$i-$v.png"
    spectacle -b -n -a -o "$f" >/dev/null 2>&1
    sleep 1
    shots+=("$f")
    i=$((i + 1))
done
close_app
bash "$repo/tools/sheet.sh" "$out" "${shots[@]}"

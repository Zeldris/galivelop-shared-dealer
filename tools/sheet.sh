#!/usr/bin/env bash
# Mounts screenshots in one sheet at half size, so an agent reads one image instead of several.
#   bash tools/sheet.sh <out.png> <img>...          2 columns, half size
#   SHEET_SCALE=1 bash tools/sheet.sh <out.png> ... full size (fine detail: 1 px borders)
# Needs ffmpeg. All images should be the same size (captures of the same window).
set -euo pipefail

if [ $# -lt 2 ]; then
    echo "usage: sheet.sh <out.png> <img>..." >&2
    exit 2
fi
out=$1
shift
scale=${SHEET_SCALE:-0.5}
n=$#
cols=$((n < 2 ? 1 : 2))
rows=$(((n + cols - 1) / cols))

inputs=()
labels=""
for i in $(seq 0 $((n - 1))); do
    inputs+=(-i "${@:$((i + 1)):1}")
    labels+="[$i:v]"
done
ffmpeg -loglevel error -y "${inputs[@]}" -filter_complex \
    "${labels}concat=n=$n:v=1:a=0,scale=iw*$scale:-1,tile=${cols}x${rows}:padding=4:color=white" \
    -frames:v 1 -update 1 "$out"
echo "sheet: $out ($n images)"

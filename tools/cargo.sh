#!/usr/bin/env bash
# Runs cargo in app/ (the Rust workspace): on the host when it has cargo and a C linker (cc), otherwise inside the
# gvade-build distrobox box. Both share app/target, so a host with cargo but no cc must not build: it would reuse the
# box's binaries, linked against another glibc.
# A test run gets its own TMPDIR under ~/.cache, removed on exit: /tmp has a per-user quota shared with other sessions.
set -euo pipefail

# The workspace, wherever this is called from.
app_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/../app" && pwd)

own_tmp=
if [ "${1:-}" = test ]; then
    mkdir -p "$HOME/.cache"
    own_tmp=$(mktemp -d "$HOME/.cache/gvsd-test.XXXXXX")
    trap 'rm -rf "$own_tmp"' EXIT
    export TMPDIR="$own_tmp"
fi

# Becomes the command, unless there is a folder to remove after it.
run() {
    if [ -z "$own_tmp" ]; then
        exec "$@"
    fi
    "$@"
    exit
}

if command -v cargo >/dev/null 2>&1 && command -v cc >/dev/null 2>&1; then
    cd "$app_dir"
    run cargo "$@"
fi

# The list is read whole first: piped to `grep -q`, distrobox dies of SIGPIPE and pipefail says there is no box.
boxes=
if command -v distrobox >/dev/null 2>&1; then
    boxes=$(distrobox list 2>/dev/null) || true
fi

if grep -qE '\|[[:space:]]*gvade-build[[:space:]]*\|' <<<"$boxes"; then
    quoted=${*:+$(printf '%q ' "$@")}
    # The box does not inherit TMPDIR from here.
    tmp=${own_tmp:+"export TMPDIR=$(printf '%q' "$own_tmp") && "}
    run distrobox enter gvade-build -- bash -lc "${tmp}cd $(printf '%q' "$app_dir") && cargo ${quoted}"
fi

echo "cargo is missing: install Rust or set up the gvade-build box, see docs/build.md" >&2
exit 1

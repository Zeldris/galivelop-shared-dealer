#!/usr/bin/env bash
# Opens gvsd-app on this machine (the Steam Deck) with the CLI of this checkout.
#   bash tools/start.sh            uses ~/.local/bin/gvsd-app, downloading it first if it is missing
#   bash tools/start.sh --update   downloads the newest binary of the CI for the current branch (main if it has no runs) first
# The binary comes from the CI (.github/workflows/app-binary.yml): the box's binaries do not start on SteamOS.
# Needs `gh` logged in to download. Extra arguments go to the app.
set -euo pipefail

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
bin_dir="$HOME/.local/bin"
app="$bin_dir/gvsd-app"

update=0
if [ "${1:-}" = --update ]; then
    update=1
    shift
fi

tmp=""
trap '[ -z "$tmp" ] || rm -rf "$tmp"' EXIT

# The id of the newest run of app-binary.yml on a branch (more `gh run list` flags may follow); empty if none.
newest_run() {
    local branch=$1
    shift
    gh run list -R Zeldris/galivelop-shared-dealer --workflow app-binary.yml --branch "$branch" "$@" \
        --limit 1 --json databaseId -q '.[0].databaseId'
}

download() {
    local branch run="" tried=""
    branch=$(git -C "$repo" rev-parse --abbrev-ref HEAD)
    # A detached HEAD has no branch to ask for: only main.
    if [ "$branch" != HEAD ] && [ "$branch" != main ]; then
        run=$(newest_run "$branch" --status success)
        tried="$branch nor "
        if [ -z "$run" ]; then
            # main only for a branch that never ran: with a red or unfinished run, main's binary is an older one.
            local any
            any=$(newest_run "$branch")
            if [ -n "$any" ]; then
                echo "start: app-binary.yml ran on $branch but no run is green; wait for the CI or fix it" >&2
                exit 1
            fi
            branch=main
        fi
    else
        branch=main
    fi
    [ -n "$run" ] || run=$(newest_run "$branch" --status success)
    if [ -z "$run" ]; then
        echo "start: no green run of app-binary.yml on ${tried}main; push a change under app/ or run it by hand" >&2
        exit 1
    fi
    echo "start: downloading gvsd-app from run $run ($branch)"
    mkdir -p "$bin_dir"
    tmp=$(mktemp -d)
    gh run download "$run" -R Zeldris/galivelop-shared-dealer -n gvsd-app-linux-x86_64 -D "$tmp"
    install -m 755 "$tmp/gvsd-app" "$app"
    rm -rf "$tmp"
}

if [ "$update" = 1 ] || [ ! -x "$app" ]; then
    download
fi

# The CLI: gvsd from the PATH, else this checkout's through a small wrapper (GVSD_BIN must be one executable).
if [ -z "${GVSD_BIN:-}" ] && ! command -v gvsd >/dev/null 2>&1; then
    wrapper="$HOME/.cache/gvsd/gvsd"
    mkdir -p "$(dirname "$wrapper")"
    # bash, not sh: %q writes $'...' for some paths and dash does not expand it.
    printf '#!/usr/bin/env bash\nPYTHONPATH=%q exec python3 -m gvsd "$@"\n' "$repo" >"$wrapper"
    chmod +x "$wrapper"
    export GVSD_BIN="$wrapper"
fi

exec "$app" "$@"

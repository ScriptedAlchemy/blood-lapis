#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
work=$(mktemp -d "${TMPDIR:-/tmp}/lapis-linux.XXXXXX")
trap 'rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM
cp "$root"/*.blood "$work/"
cp "$root/package.lock" "$work/"
cp "$root/tools/linux/client.blood.in" "$work/client.blood"
(
    cd "$work"
    BLOOD_CPU=generic blood build lapis.main --offline "$@" -o "$work/client"
)
mkdir -p "$root/.blood"
cp "$work/client" "$root/.blood/linux-client"

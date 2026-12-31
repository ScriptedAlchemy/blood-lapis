#!/bin/sh
# Build from an ARM64 Linux sysroot copied from a Lapis. No device changes.
set -eu
cd "$(dirname "$0")"
mkdir -p .blood/lib
if [ "$#" -eq 1 ]; then
    ssh -o BatchMode=yes "$1" 'cd /lib/aarch64-linux-gnu && tar -chf - libsystemd.so.0 libgstreamer-1.0.so.0 libgstapp-1.0.so.0 libcairo.so.2 libgobject-2.0.so.0' | tar -xf - -C .blood/lib
fi
test -f .blood/lib/libsystemd.so.0 || { echo "Pass the SSH host of your Lapis." >&2; exit 1; }
tmp=$(mktemp -d .blood/link.XXXXXX)
trap 'rm -rf "$tmp"' EXIT
BLOOD_CPU=generic blood build --target linux-arm64 --emit ir -o "$tmp/ir"
(
    cd "$tmp"
    # `ui` also has desktop windows, whose C code is not built here. Separate sections let the linker
    # drop the functions that call it.
    printf '%s\n' ir/*.ll | xargs -P 4 -n 8 "${CLANG:-clang}" --target=aarch64-linux-gnu -march=armv8-a -O1 -ffunction-sections -fdata-sections -c
    zig cc -target aarch64-linux-gnu.2.41 -mcpu=baseline -Wl,--gc-sections *.o ../lib/*.so.* -o ../counter
)

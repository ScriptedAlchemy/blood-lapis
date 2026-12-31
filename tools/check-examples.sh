#!/bin/sh
# Test lapis_ui with the lapis source of this checkout, and build every full README program as a
# separate consumer of it. Run `blood pkg fetch` here and in lapis-ui first.
# A full program is a ```blood block whose first line is `namespace example`.
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/lapis-examples.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' HUP INT TERM

mkdir "$tmp/programs" "$tmp/work" "$tmp/work/example"
awk -v dir="$tmp/programs" '
    !fenced && /^```blood[ \t]*$/ { fenced = 1; first = 1; next }
    fenced && /^```[ \t]*$/ { fenced = 0; if (out) close(out); out = ""; next }
    fenced && first { first = 0; if ($0 == "namespace example") out = dir "/" ++n ".blood" }
    out { print > out }
    END { if (fenced) { print "README.md: unclosed blood block" > "/dev/stderr"; exit 1 } }
' "$root/README.md"

# Only a workspace root may pin the toolchain, so move the pin there.
package() {
    mkdir "$tmp/work/$2"
    cp "$1"/*.blood "$tmp/work/$2/"
    sed '/^ *toolchain:/d' "$1/package.blood" > "$tmp/work/$2/package.blood"
}
package "$root" lapis
package "$root/lapis-display" lapis-display
package "$root/lapis-ui" lapis-ui
sed 's|name: "lapis", source: .Git {[^}]*}|name: "lapis", source: .Path { path: "../lapis" }|' "$root/lapis-ui/package.blood" |
    sed '/^ *toolchain:/d' > "$tmp/work/lapis-ui/package.blood"
grep -q 'path: "../lapis"' "$tmp/work/lapis-ui/package.blood"
{
    echo 'Workspace {'
    echo '    members: ["lapis", "lapis-display", "lapis-ui", "example"]'
    sed -n '/^ *toolchain:/p' "$root/package.blood"
    echo '}'
} > "$tmp/work/workspace.blood"
cat > "$tmp/work/example/package.blood" <<'EOF'
Package {
    name: "example"
    deps: [
        Dep { name: "lapis", source: .Path { path: "../lapis" }, allow_ffi: true, caps: [.Process] }
        Dep { name: "lapis_display", source: .Path { path: "../lapis-display" }, caps: [.Fs, .Process] }
        Dep { name: "lapis_ui", source: .Path { path: "../lapis-ui" }, allow_ffi: true, caps: [.Process] }
        Dep { name: "ui", source: .Blood, allow_ffi: true, allow_callbacks: ["blood_ui_live_relayout_cb"] }
    ]
}
EOF

cd "$tmp/work"
echo 'namespace example' > example/example.blood
blood pkg lock --offline
blood --db "$tmp/db" test lapis_ui
count=0
failed=0
for program in "$tmp"/programs/*.blood; do
    [ -f "$program" ] || continue
    count=$((count + 1))
    name=$(basename "$program" .blood)
    cp "$program" example/example.blood
    if BLOOD_CPU=generic blood --db "$tmp/db" build example.main --target linux-arm64 --emit ir --offline -o "$tmp/ir-$name"; then
        echo "README example $name: ok"
    else
        echo "README example $name: FAILED" >&2
        failed=$((failed + 1))
    fi
done

if [ "$count" -eq 0 ]; then
    echo "README.md has no blood program starting with 'namespace example'" >&2
    exit 1
fi
echo "$((count - failed)) of $count README examples build"
[ "$failed" -eq 0 ]

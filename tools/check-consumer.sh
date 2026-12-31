#!/bin/sh
# Fetch the last commit of this checkout the way an application does, and run bare checks in it.
# Blood refuses an ungranted capability only in a fetched package, so a workspace cannot show this.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
rev=$(git -C "$root" rev-parse HEAD)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/lapis-consumer.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' HUP INT TERM

check() {
    mkdir "$tmp/$1"
    cd "$tmp/$1"
    cat > package.blood <<EOF
Package {
    name: "example"
    toolchain: "0.0.28"
    deps: [
        Dep { name: "lapis", source: .Git { url: "file://$root", rev: "$rev" }, caps: [.Process], allow_ffi: true }
        $2
    ]
}
EOF
    cat > main.blood
    blood pkg lock
    blood check
    blood lint
    echo "$1: ok"
}

check "without-file-access" "" <<'EOF'
namespace example
pub fn main() -> u8 {
    provide { std.sys.Host, lapis.Device } {
        let bus = lapis.Bus.open() ?? return 1
        defer bus.close()
        0
    }
}
EOF
check "with-monitor-helpers" "Dep { name: \"lapis_display\", source: .Git { url: \"file://$root\", rev: \"$rev\", path: \"lapis-display\" }, caps: [.Fs, .Process] }" <<'EOF'
namespace example
pub fn main() -> u8 {
    provide { std.sys.Host } {
        let page = lapis_display.show_page("https://example.com") ?? return 1
        let _ = page.wait() ?? return 2
        0
    }
}
EOF

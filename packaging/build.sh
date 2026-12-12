#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
project="$PWD"
version="0.1.10"
ice_ref=31ab2d1b4d0b12e94ec7346d9994998c4b02ff25
panel_ref=78aa46754cf2228cd5aa9564d8a0d37b3f25255c
legacy_panel_ref=b8e396c03574aff3117fc3be4cb4cbc53efd0088
temp="$(mktemp -d)"
archive=""
trap 'rm -rf "$temp"; if [[ -n "$archive" ]]; then rm -f "$archive"; fi' EXIT
root="$temp/package"

fetch() {
    local repository="$1" revision="$2" directory="$3" provided="$4"
    if [[ -n "$provided" ]]; then
        git -C "$provided" archive "$revision" | tar -x -C "$directory"
    else
        git -C "$directory" init -q
        git -C "$directory" fetch -q --depth 1 "$repository" "$revision"
        git -C "$directory" archive FETCH_HEAD | tar -x -C "$directory"
        rm -rf "$directory/.git"
    fi
}

mkdir -p "$temp/ice" "$temp/panel" "$temp/panel-legacy"
fetch https://github.com/iDvel/rime-ice.git "$ice_ref" "$temp/ice" "${LEMON_RIME_ICE_SOURCE:-}"
fetch https://github.com/wengxt/gnome-shell-extension-kimpanel.git "$panel_ref" "$temp/panel" "${LEMON_KIMPANEL_SOURCE:-}"
fetch https://github.com/wengxt/gnome-shell-extension-kimpanel.git "$legacy_panel_ref" "$temp/panel-legacy" "${LEMON_KIMPANEL_SOURCE:-}"

install -d "$root/DEBIAN" "$root/usr/bin" "$root/usr/lib/lemon-ime" \
    "$root/usr/share/applications" "$root/usr/share/doc/lemon-ime"
install -m 644 app/{settings,configuration,options}.py app/style.css "$root/usr/lib/lemon-ime/"
install -m 755 app/brave-x11 "$root/usr/lib/lemon-ime/"
install -m 644 packaging/local.keyboard.lemon.desktop "$root/usr/share/applications/"
cat > "$root/usr/bin/lemon-ime" <<'LAUNCHER'
#!/bin/sh
exec /usr/bin/python3 /usr/lib/lemon-ime/settings.py "$@"
LAUNCHER
chmod 755 "$root/usr/bin/lemon-ime"

cat > "$root/DEBIAN/control" <<CONTROL
Package: lemon-ime
Version: $version
Architecture: all
Section: utils
Priority: optional
Maintainer: Qingning IME contributors
Depends: fcitx5 (>= 5.0.14), fcitx5-module-xorg | fcitx5-modules (>= 5.1.7), fcitx5-rime (>= 5.0.11), librime-plugin-lua (>= 1.7.3), fcitx5-frontend-gtk3, fcitx5-frontend-gtk4, fcitx5-frontend-qt5, fonts-noto-cjk, im-config, python3, python3-gi, python3-ruamel.yaml, gir1.2-gtk-4.0 (>= 4.6), gir1.2-adw-1 (>= 1.1)
Recommends: fcitx5-config-qt, fcitx5-frontend-qt6
Description: Qingning Chinese input method for Zorin OS
 Rime-based full Pinyin and double Pinyin with offline tools, phrases,
 a native preferences application and light/dark candidate panels.
CONTROL
install -m 644 "$temp/ice/LICENSE" "$root/usr/share/doc/lemon-ime/Rime-Ice-GPL-3"
install -m 644 "$temp/panel/COPYING" "$root/usr/share/doc/lemon-ime/Kimpanel-GPL-2"
install -m 644 LICENSE README.md packaging/copyright "$root/usr/share/doc/lemon-ime/"

/usr/bin/python3 packaging/build_data.py "$temp/ice" "$root/usr/share/rime-data"
/usr/bin/python3 packaging/build_theme.py "$root"
/usr/bin/python3 packaging/build_panel.py "$temp/panel" "$root" 46
/usr/bin/python3 packaging/build_panel.py "$temp/panel-legacy" "$root" 43
glib-compile-schemas --strict --dry-run "$root/usr/share/glib-2.0/schemas"

out="${LEMON_DIST_DIR:-$project/dist}"
mkdir -p "$out"
archive="$(mktemp "$out/.lemon-ime.XXXXXX")"
dpkg-deb --root-owner-group -Zxz -z6 --threads-max=1 --build "$root" "$archive"
chmod 644 "$archive"
mv -f "$archive" "$out/lemon-ime_${version}_all.deb"

if [[ "${LEMON_ARCHIVE_UPSTREAM:-0}" == 1 ]]; then
    source_archive="$out/lemon-ime_${version}_upstream-source.tar.gz"
    archive="$(mktemp "$out/.lemon-ime-source.XXXXXX")"
    tar -C "$temp" -czf "$archive" ice panel panel-legacy
    chmod 644 "$archive"
    mv -f "$archive" "$source_archive"
fi

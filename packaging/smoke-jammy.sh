#!/usr/bin/env bash
set -euo pipefail

command -v gdbus >/dev/null

export XDG_RUNTIME_DIR
XDG_RUNTIME_DIR="$(mktemp -d)"
export PYTHONPATH=/usr/lib/lemon-ime GTK_IM_MODULE=fcitx XMODIFIERS=@im=fcitx GSK_RENDERER=cairo GTK_A11Y=none
trap 'jobs -pr | xargs -r kill 2>/dev/null || true; rm -rf "$XDG_RUNTIME_DIR"' EXIT

apply_settings() {
/usr/bin/python3 - <<'PY'
from configuration import Configuration
from options import Options

print(Configuration().apply(Options(page=2), [("qlemail", "测试短语")]))
PY
}
apply_settings
fcitx5 > "$XDG_RUNTIME_DIR/fcitx.log" 2>&1 &

for _ in {1..60}; do
    if gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
        --method org.freedesktop.DBus.NameHasOwner org.fcitx.Fcitx5 | grep -q true; then
        break
    fi
    sleep .25
done
apply_settings

/usr/bin/python3 - "$XDG_RUNTIME_DIR/commit" <<'PY' &
from pathlib import Path
import sys

from settings import Application, Gtk

path = Path(sys.argv[1])
app = Application()

def open_test_entry(application):
    if application.get_active_window() is None:
        raise RuntimeError("Qingning preferences did not open")
    window = Gtk.ApplicationWindow(application=application, title="Qingning smoke test", default_width=500)
    entry = Gtk.Entry()
    entry.connect("changed", lambda widget: path.write_text(widget.get_text(), encoding="utf-8"))
    window.set_child(entry)
    window.present()
    entry.grab_focus()

app.connect_after("activate", open_test_entry)
raise SystemExit(app.run([]))
PY
client="$(timeout 10s xdotool search --sync --onlyvisible --name '^Qingning smoke test$' | head -1)"
xdotool windowfocus --sync "$client"
gdbus call --session --dest org.fcitx.Fcitx5 --object-path /controller \
    --method org.fcitx.Fcitx.Controller1.SetCurrentIM rime >/dev/null

schema=""
for _ in {1..100}; do
    schema="$(gdbus call --session --dest org.fcitx.Fcitx5 --object-path /rime \
        --method org.fcitx.Fcitx.Rime1.GetCurrentSchema 2>/dev/null || true)"
    if [[ "$schema" == "('lemon_pinyin',)" ]]; then
        break
    fi
    sleep .5
done
if [[ "$schema" != "('lemon_pinyin',)" ]]; then
    tail -20 "$XDG_RUNTIME_DIR/fcitx.log"
    exit 1
fi

/usr/bin/python3 - <<'PYTEST'
from configuration import Configuration, yaml_object

schema = Configuration().rime / "build/lemon_pinyin.schema.yaml"
assert yaml_object(schema)["menu"]["page_size"] == 9
PYTEST

for code in nihao zzunit2.5km qlemail; do
    xdotool type --delay 35 "$code"
    sleep .2
    xdotool key space
    sleep .2
done
if [[ "$(cat "$XDG_RUNTIME_DIR/commit")" != "你好2500 m测试短语" ]]; then
    cat "$XDG_RUNTIME_DIR/commit"
    tail -20 "$XDG_RUNTIME_DIR/fcitx.log"
    exit 1
fi
echo "Ubuntu 22.04 package installed and Qingning input verified"

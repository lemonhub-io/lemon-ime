#!/usr/bin/env bash
set -euo pipefail

command -v gdbus >/dev/null

export LC_ALL=C.UTF-8
export XDG_RUNTIME_DIR
XDG_RUNTIME_DIR="$(mktemp -d)"
export PYTHONPATH=/usr/lib/lemon-ime GTK_IM_MODULE=fcitx XMODIFIERS=@im=fcitx GSK_RENDERER=cairo GTK_A11Y=none
trap 'jobs -pr | xargs -r kill 2>/dev/null || true; rm -rf "$XDG_RUNTIME_DIR"' EXIT

apply_settings() {
/usr/bin/python3 - <<'PY'
from configuration import Configuration, enable_system
from options import Options

print(enable_system())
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

lemon-ime > "$XDG_RUNTIME_DIR/preferences.log" 2>&1 &
if ! timeout 10s xdotool search --sync --onlyvisible --name '^青柠输入法$' >/dev/null; then
    cat "$XDG_RUNTIME_DIR/preferences.log"
    exit 1
fi

# Start in a direct GTK/Fcitx context, where activation used to stay local.
zenity --entry --title="Qingning direct client" --text="Input test" >/dev/null 2>&1 &
client="$(timeout 10s xdotool search --sync --onlyvisible --name '^Qingning direct client$' | head -1)"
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

# The second program uses the IBus bridge, as GNOME native input does.
GTK_IM_MODULE=ibus timeout 45s zenity --entry --title="Qingning external editor" --text="Input test" \
    > "$XDG_RUNTIME_DIR/commit" 2> "$XDG_RUNTIME_DIR/editor.log" &
editor_pid=$!
editor="$(timeout 10s xdotool search --sync --onlyvisible --name '^Qingning external editor$' | head -1)"
xdotool windowfocus --sync "$editor"
sleep .4
/usr/bin/python3 - <<'PYTEST'
from configuration import Controller, FCITX_SERVICE, IBUS_SERVICE

controller = Controller()
owner = controller.name_owner(FCITX_SERVICE)
assert owner and owner == controller.name_owner(IBUS_SERVICE)
assert controller.call("CurrentInputMethod")[0] == "rime"
PYTEST

xdotool type --delay 35 nihaox
xdotool key BackSpace
if ! timeout 5s xdotool search --sync --onlyvisible --name '^Fcitx5 Input Window$' >/dev/null; then
    tail -20 "$XDG_RUNTIME_DIR/fcitx.log"
    exit 1
fi
xdotool key space
sleep .2
xdotool key BackSpace

for code in zzunit2.5km qlemail; do
    xdotool type --delay 35 "$code"
    sleep .2
    xdotool key space
    sleep .2
done
xdotool key Return
wait "$editor_pid"
if [[ "$(cat "$XDG_RUNTIME_DIR/commit")" != "你2500 m测试短语" ]]; then
    cat "$XDG_RUNTIME_DIR/commit" "$XDG_RUNTIME_DIR/editor.log"
    tail -20 "$XDG_RUNTIME_DIR/fcitx.log"
    exit 1
fi
echo "Independent IBus editor verified candidate window, composition editing, commits and Backspace"

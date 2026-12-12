import configparser
from dataclasses import asdict
from io import StringIO
import json
import os
from pathlib import Path
import re
from stat import S_IMODE
import subprocess
from tempfile import NamedTemporaryFile

from gi.repository import Gio, GLib
from ruamel.yaml import YAML

from options import Options, PAGES, SCHEMES

PANEL = "lemon-panel@keyboard.local"
LEGACY_PANEL = "lemon-panel-legacy@keyboard.local"
LEGACY_LOADER = '-- Qingning legacy Lua loader\nlemon_tools = require("lemon_tools")\n'
PANEL_SCHEMA = "local.keyboard.lemon.panel"
UPSTREAM_PANEL = "kimpanel@kde.org"
RIME_SHARE = Path("/usr/share/rime-data")
ADDON_CONFIG = "fcitx://config/addon/"
GLOBAL_CONFIG = "fcitx://config/global"
FCITX_SERVICE = "org.fcitx.Fcitx5"
IBUS_SERVICE = "org.freedesktop.IBus"
PANEL_SERVICE = "org.kde.impanel"
CONTROLLER = "org.fcitx.Fcitx.Controller1"
LEGACY_SNOOPER_APPS = "FCITX_NO_SNOOPER_APPS=.*chrome.*,.*chromium.*,.*brave.*,firefox.*,Do.*"
BRAVE_LAUNCHER = "/usr/lib/lemon-ime/brave-x11"
BRAVE_EXECUTABLES = {"brave", "brave-browser", "brave-browser-stable", "brave-browser-beta", "brave-browser-nightly"}


def xdg_path(variable, fallback):
    path = Path(os.environ.get(variable, ""))
    return path if path.is_absolute() else Path.home() / fallback


def save_text(path, value, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == value:
        return False
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(value)
            if mode is not None:
                os.fchmod(output.fileno(), mode)
            output.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    return True


def yaml_object(path):
    if not path.exists():
        return {}
    value = YAML().load(path)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"无法合并设置 {path}")
    return value


def yaml_text(data):
    output = StringIO()
    YAML().dump(data, output)
    return output.getvalue()


class Controller:
    def __init__(self, bus=None):
        self.bus = bus or Gio.bus_get_sync(Gio.BusType.SESSION)

    def call(self, method, signature=None, arguments=(), timeout=5000):
        return self.bus.call_sync(
            FCITX_SERVICE, "/controller", CONTROLLER, method,
            GLib.Variant(signature, arguments) if signature else None,
            None, Gio.DBusCallFlags.NO_AUTO_START, timeout, None,
        ).unpack()

    def name_owner(self, service):
        try:
            owner, = self.bus.call_sync(
                "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetNameOwner",
                GLib.Variant("(s)", (service,)), None, Gio.DBusCallFlags.NONE, 3000, None,
            ).unpack()
            return owner
        except GLib.Error as error:
            if Gio.DBusError.get_remote_error(error) != "org.freedesktop.DBus.Error.NameHasNoOwner":
                raise
            return None

    def connected(self):
        return self.name_owner(FCITX_SERVICE) is not None

    def desktop_status(self):
        owner = self.name_owner(FCITX_SERVICE)
        if owner is None:
            return "尚未连接 Fcitx5"
        if not gnome_wayland():
            return "已连接 Fcitx5"
        if owner != self.name_owner(IBUS_SERVICE):
            return "GNOME 输入通道尚未接入 请启用系统输入后重新登录"
        if self.name_owner(PANEL_SERVICE) is None or self.call("CurrentUI")[0] != "kimpanel":
            return "GNOME 输入已接入 候选面板尚未连接"
        return "GNOME 输入和候选面板已连接"

    def share_input_state(self):
        values, _ = self.call("GetConfig", "(s)", (GLOBAL_CONFIG,))
        behavior = values.get("Behavior", {})
        if behavior.get("ShareInputState") == "All" and behavior.get("ActiveByDefault") is True:
            return
        behavior = GLib.Variant("a{sv}", {
            "ShareInputState": GLib.Variant("s", "All"),
            "ActiveByDefault": GLib.Variant("b", True),
        })
        self.call("SetConfig", "(sv)", (GLOBAL_CONFIG, GLib.Variant("a{sv}", {"Behavior": behavior})))

    def add_rime(self):
        group, = self.call("CurrentInputMethodGroup")
        layout, entries = self.call("InputMethodGroupInfo", "(s)", (group,))
        if not any(name == "rime" for name, _ in entries):
            if not any(method[0] == "rime" for method in self.call("AvailableInputMethods")[0]):
                raise ValueError("Fcitx5 尚未载入 Rime 请重新登录")
            self.call("SetInputMethodGroupInfo", "(ssa(ss))", (group, layout, [*entries, ("rime", "")]))

    def set_config(self, addon, values, timeout=5000):
        self.call("SetConfig", "(sv)", (ADDON_CONFIG + addon, GLib.Variant("a{sv}", {
            key: GLib.Variant("s", value) for key, value in values.items()
        })), timeout=timeout)


class Configuration:
    def __init__(self):
        config_home = xdg_path("XDG_CONFIG_HOME", ".config")
        data_home = xdg_path("XDG_DATA_HOME", ".local/share")
        self.options_file = config_home / "lemon-ime/settings.json"
        self.desktop_enabled = config_home / "lemon-ime/desktop-enabled"
        self.fcitx_conf = xdg_path("FCITX_CONFIG_HOME", config_home / "fcitx5") / "conf/classicui.conf"
        self.rime = xdg_path("FCITX_DATA_HOME", data_home / "fcitx5") / "rime"
        self.phrase_file = self.rime / "lemon_phrases.txt"

    def load_options(self):
        if not self.options_file.exists():
            return Options()
        try:
            return Options(**json.loads(self.options_file.read_text(encoding="utf-8")))
        except (ValueError, TypeError) as error:
            raise ValueError(f"无法读取设置 {self.options_file}") from error

    def load_phrases(self):
        if not self.phrase_file.exists():
            return []
        phrases = []
        for number, line in enumerate(self.phrase_file.read_text(encoding="utf-8").splitlines(), 1):
            if not line or line.startswith("#"):
                continue
            fields = line.split("\t")
            if len(fields) not in (2, 3):
                raise ValueError(f"快捷短语第 {number} 行无法读取")
            phrases.append((fields[1], fields[0]))
        return phrases

    def phrase_text(self, phrases):
        lines = ["# Rime table", "# coding: utf-8", "#@/db_name\tlemon_phrases.txt", "#@/db_type\ttabledb", ""]
        seen = set()
        for index, (code, phrase) in enumerate(phrases, 1):
            if not re.fullmatch("[a-z]{2,32}", code) or code.startswith("zz"):
                raise ValueError(f"第 {index} 条短语的编码需为 2 到 32 个小写字母且不能以 zz 开头")
            if not phrase or phrase.startswith("#") or len(phrase) > 300 or any(ord(c) < 32 for c in phrase):
                raise ValueError(f"第 {index} 条短语需填写 1 到 300 个字符")
            if (code, phrase) in seen:
                raise ValueError(f"第 {index} 条短语重复")
            seen.add((code, phrase))
            lines.append(f"{phrase}\t{code}\t{len(phrases) - index + 1}")
        return "\n".join(lines) + "\n"

    def schema_changes(self, options):
        preferred = tuple(SCHEMES)[options.scheme]
        default_custom = self.rime / "default.custom.yaml"
        source = yaml_object(default_custom)
        patch = source.setdefault("patch", {})
        if not isinstance(patch, dict) or any(key.startswith("schema_list/") for key in patch if isinstance(key, str)):
            raise ValueError("现有 Rime 方案列表使用了独立补丁 请先合并到 schema_list")
        if "schema_list" in patch:
            existing = patch["schema_list"]
        else:
            local_default = self.rime / "default.yaml"
            existing = yaml_object(local_default if local_default.exists() else RIME_SHARE / "default.yaml").get("schema_list", [])
        if not isinstance(existing, list) or any(not isinstance(item, dict) or "schema" not in item for item in existing):
            raise ValueError("现有 Rime 方案列表无法合并")
        ordered = [preferred, *(name for name in SCHEMES if name != preferred)]
        patch["schema_list"] = [
            *({"schema": name} for name in ordered),
            *(item for item in existing if item["schema"] not in SCHEMES),
        ]
        changes = {default_custom: yaml_text(source)}

        for name in SCHEMES:
            path = self.rime / f"{name}.custom.yaml"
            document = yaml_object(path)
            patch = document.setdefault("patch", {})
            if not isinstance(patch, dict):
                raise ValueError(f"无法合并设置 {path}")
            patch["menu/page_size"] = PAGES[options.page]
            patch["ascii_composer/switch_key/Shift_L"] = "inline_ascii" if options.shift else "noop"
            # The switch order is retained from the pinned upstream schema.
            patch["switches/@2/reset"] = int(options.traditional)
            if name == "lemon_pinyin":
                key = "speller/algebra/+"
                variants = [
                    "derive/^([zcs])h/$1/", "derive/^([zcs])([^h])/$1h$2/",
                    "derive/^l/n/", "derive/^n/l/",
                    "derive/ang$/an/", "derive/an$/ang/",
                    "derive/eng$/en/", "derive/en$/eng/",
                    "derive/ing$/in/", "derive/in$/ing/",
                ]
                original = patch.get(key, [])
                if not isinstance(original, list):
                    raise ValueError("现有全拼模糊音补丁无法合并")
                active = [rule for rule in original if rule not in variants]
                if options.fuzzy:
                    active.extend(variants)
                if active:
                    patch[key] = active
                else:
                    patch.pop(key, None)
            changes[path] = yaml_text(document)
        return changes

    def lua_compatibility_changes(self):
        compatibility = self.rime / "lemon_runtime.yaml"
        old_plugin = package_before("librime-plugin-lua", "1.10")
        if not old_plugin:
            return {compatibility: "{}\n"} if compatibility.exists() else {}

        changes = {compatibility: (RIME_SHARE / "lemon_runtime_legacy.yaml").read_text(encoding="utf-8")}
        path = self.rime / "rime.lua"
        original = ""
        if path.exists():
            original = path.read_text(encoding="utf-8-sig")
        elif (RIME_SHARE / "rime.lua").exists():
            original = f'dofile("{RIME_SHARE}/rime.lua")\n'
        if LEGACY_LOADER not in original:
            # Lua runs this file before looking up any globals referenced by the schemes.
            first, _, rest = original.partition("\n")
            if first.startswith("#!"):
                changes[path] = first + "\n" + LEGACY_LOADER + rest
            else:
                changes[path] = LEGACY_LOADER + original
        return changes

    def apply(self, options, phrases):
        phrase_text = self.phrase_text(phrases)
        schema_changes = self.schema_changes(options)
        schema_changes.update(self.lua_compatibility_changes())
        controller = Controller()
        connected = controller.connected()
        theme = {
            "Theme": "lemon-dark" if options.theme == 2 else "lemon-light",
            "DarkTheme": "lemon-dark",
            "UseDarkTheme": "True" if options.theme == 0 else "False",
            "UseAccentColor": "False",
            "Vertical Candidate List": "True" if options.vertical else "False",
            "Font": "Sans 12",
        }

        if package_before("fcitx5", "5.1"):
            theme.pop("UseDarkTheme")
            theme.pop("DarkTheme")
            theme.pop("UseAccentColor")
            if options.theme == 0:
                interface = Gio.SettingsSchemaSource.get_default().lookup("org.gnome.desktop.interface", True)
                if interface and interface.has_key("color-scheme"):
                    settings = Gio.Settings.new_full(interface, None, None)
                    if settings.get_string("color-scheme") == "prefer-dark":
                        theme["Theme"] = "lemon-dark"

        if not connected:
            classic = configparser.ConfigParser(interpolation=None, strict=False)
            classic.optionxform = str
            if self.fcitx_conf.exists():
                classic.read_string("[DEFAULT]\n" + self.fcitx_conf.read_text(encoding="utf-8"))
            classic["DEFAULT"].update(theme)
            output = StringIO()
            classic.write(output, space_around_delimiters=False)
            # Fcitx stores scalar addon options at the top level of its INI file.
            save_text(self.fcitx_conf, output.getvalue().removeprefix("[DEFAULT]\n").rstrip() + "\n")

        default_custom = self.rime / "default.custom.yaml"
        backup = self.rime / "default.custom.yaml.before-lemon"
        if default_custom.exists() and not self.options_file.exists() and not backup.exists():
            save_text(backup, default_custom.read_text(encoding="utf-8"))
        lua_path = self.rime / "rime.lua"
        lua_backup = self.rime / "rime.lua.before-lemon"
        if lua_path in schema_changes and lua_path.exists() and not lua_backup.exists():
            save_text(lua_backup, lua_path.read_text(encoding="utf-8"))
        changed = save_text(self.phrase_file, phrase_text)
        for path, value in schema_changes.items():
            changed |= save_text(path, value)
        first_apply = not self.options_file.exists()
        save_text(self.options_file, json.dumps(asdict(options), ensure_ascii=False, indent=2) + "\n")

        schema = Gio.SettingsSchemaSource.get_default().lookup(PANEL_SCHEMA, True)
        if schema:
            settings = Gio.Settings.new_full(schema, None, None)
            settings.set_string("theme", ("system", "light", "dark")[options.theme])
            settings.set_boolean("vertical", options.vertical)
            Gio.Settings.sync()

        if not connected:
            return "设置已保存 启用系统输入法后请重新登录"

        controller.add_rime()
        if self.desktop_enabled.is_file():
            controller.share_input_state()
        configure_brave_x11()
        controller.set_config("classicui", theme)
        if changed or not (self.rime / "build" / f"{tuple(SCHEMES)[options.scheme]}.schema.yaml").exists():
            controller.set_config("rime/deploy", {}, timeout=90000)
            return "设置已保存 Rime 正在部署"
        if first_apply:
            return "青柠方案已添加 在输入框切换到 Rime 后按 F4"
        return "设置已保存"


def run_command(*arguments):
    result = subprocess.run(arguments, check=False, capture_output=True, text=True, timeout=15)
    if result.returncode:
        raise ValueError(result.stderr.strip() or result.stdout.strip() or "系统操作未完成")
    return result.stdout


def package_before(name, version):
    installed = run_command("dpkg-query", "-W", "-f=${Version}", name).strip()
    return subprocess.run(["dpkg", "--compare-versions", installed, "lt", version], check=False).returncode == 0


def gnome_wayland():
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":")
    session = os.environ.get("XDG_SESSION_TYPE") or ("wayland" if os.environ.get("WAYLAND_DISPLAY") else "")
    return session == "wayland" and "gnome" in desktop


def configure_brave_x11():
    if os.environ.get("XDG_SESSION_TYPE") != "x11":
        return

    session = Path.home() / ".xsessionrc"
    if session.is_file():
        current = session.read_text(encoding="utf-8")
        save_text(session, "".join(line for line in current.splitlines(keepends=True)
                                   if line.rstrip("\r\n") != f"export {LEGACY_SNOOPER_APPS}"))

    apps = xdg_path("XDG_DATA_HOME", ".local/share") / "applications"
    system_dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    launchers = {}
    for directory in [apps, *(Path(value) / "applications" for value in system_dirs.split(":")
                               if Path(value).is_absolute())]:
        for path in directory.glob("*.desktop"):
            launchers.setdefault(apps / path.name, path)
    desktop = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DESKTOP)
    if desktop:
        for path in Path(desktop).glob("*.desktop"):
            launchers.setdefault(path, path)

    for target, path in launchers.items():
        try:
            raw = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        updated = re.sub(
            r'^Exec=(?:env ' + re.escape(LEGACY_SNOOPER_APPS) + r' )?("[^"\n]+"|[^ \t\n]+)',
            lambda match: "Exec=" + BRAVE_LAUNCHER + " " + match[1]
            if Path(match[1].strip('"')).name in BRAVE_EXECUTABLES else match[0],
            raw, flags=re.MULTILINE,
        )
        if updated != raw:
            mode = S_IMODE(target.stat().st_mode) if target.exists() else None
            save_text(target, updated, mode=mode)


def enable_system():
    run_command("im-config", "-n", "fcitx5")
    configure_brave_x11()
    config = Configuration()
    save_text(config.desktop_enabled, "1\n")
    if gnome_wayland():
        config_home = xdg_path("XDG_CONFIG_HOME", ".config")
        autostart = config_home / "autostart/org.fcitx.Fcitx5.desktop"
        if not autostart.exists():
            save_text(autostart, "[Desktop Entry]\nType=Application\nName=Fcitx 5\n"
                      "Exec=/usr/bin/fcitx5 --replace\nOnlyShowIn=GNOME;\nNoDisplay=true\n")
        save_text(config_home / "environment.d/60-lemon-ime.conf",
                  "XMODIFIERS=@im=fcitx\nQT_IM_MODULE=fcitx\n")

        # GNOME uses the IBus bridge for native Wayland clients and XSettings for GTK under Xwayland.
        schemas = Gio.SettingsSchemaSource.get_default()
        schema = schemas.lookup("org.gnome.settings-daemon.plugins.xsettings", True)
        if schema and schema.has_key("overrides"):
            settings = Gio.Settings.new_full(schema, None, None)
            original = settings.get_value("overrides")
            overrides = {}
            for index in range(original.n_children()):
                item = original.get_child_value(index)
                overrides[item.get_child_value(0).get_string()] = item.get_child_value(1).get_variant()
            overrides["Gtk/IMModule"] = GLib.Variant("s", "fcitx")
            settings.set_value("overrides", GLib.Variant("a{sv}", overrides))

    controller = Controller()
    if controller.connected():
        controller.add_rime()
        controller.share_input_state()

    if gnome_wayland():
        try:
            enable_panel()
        except ValueError as warning:
            return f"请注销并重新登录 {warning}"
    return "系统输入已设置 请注销并重新登录"


def enable_panel():
    schema = Gio.SettingsSchemaSource.get_default().lookup("org.gnome.shell", True)
    if not schema:
        raise ValueError("找不到 GNOME 候选面板设置")
    settings = Gio.Settings.new_full(schema, None, None)
    if schema.has_key("disable-user-extensions") and settings.get_boolean("disable-user-extensions"):
        raise ValueError("请在扩展管理器开启扩展后再启用候选窗")

    enabled = settings.get_strv("enabled-extensions")
    disabled = settings.get_strv("disabled-extensions")
    loaded = run_command("gnome-extensions", "list").splitlines()
    if UPSTREAM_PANEL in run_command("gnome-extensions", "list", "--enabled").splitlines():
        return "已使用系统 Input Method Panel"

    version = run_command("gnome-shell", "--version")
    if re.search(r"\b43(?:\.|\b)", version):
        panel = LEGACY_PANEL
    elif re.search(r"\b46(?:\.|\b)", version):
        panel = PANEL
    else:
        raise ValueError("当前 GNOME 版本请使用系统 Input Method Panel 扩展")

    if panel in loaded:
        run_command("gnome-extensions", "enable", panel)
        if not Controller().name_owner(PANEL_SERVICE):
            return "已请求启用候选窗 若未显示请重新登录"
        return "候选面板已连接"

    # Newly installed system extensions are discovered at the next shell login.
    if panel not in enabled:
        settings.set_strv("enabled-extensions", [*enabled, panel])
    if panel in disabled:
        settings.set_strv("disabled-extensions", [value for value in disabled if value != panel])
    Gio.Settings.sync()
    return "候选窗将在重新登录后加载"

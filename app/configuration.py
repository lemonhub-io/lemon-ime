import configparser
from dataclasses import asdict
from io import StringIO
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import NamedTemporaryFile

from gi.repository import Gio, GLib
from ruamel.yaml import YAML

from options import Options, PAGES, SCHEMES

PANEL = "lemon-panel@keyboard.local"
PANEL_SCHEMA = "local.keyboard.lemon.panel"
UPSTREAM_PANEL = "kimpanel@kde.org"
RIME_SHARE = Path("/usr/share/rime-data")
ADDON_CONFIG = "fcitx://config/addon/"
CONTROLLER = "org.fcitx.Fcitx.Controller1"


def xdg_path(variable, fallback):
    path = Path(os.environ.get(variable, ""))
    return path if path.is_absolute() else Path.home() / fallback


def save_text(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == value:
        return False
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(value)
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
            "org.fcitx.Fcitx5", "/controller", CONTROLLER, method,
            GLib.Variant(signature, arguments) if signature else None,
            None, Gio.DBusCallFlags.NO_AUTO_START, timeout, None,
        ).unpack()

    def connected(self):
        return self.bus.call_sync(
            "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "NameHasOwner",
            GLib.Variant("(s)", ("org.fcitx.Fcitx5",)), None, Gio.DBusCallFlags.NONE, 3000, None,
        ).unpack()[0]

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
            patch["ascii_composer/switch_key/Shift_L"] = "commit_code" if options.shift else "noop"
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

    def apply(self, options, phrases):
        phrase_text = self.phrase_text(phrases)
        schema_changes = self.schema_changes(options)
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


def enable_system():
    run_command("im-config", "-n", "fcitx5")
    return "已选用 Fcitx5 请注销并重新登录"


def enable_panel():
    if UPSTREAM_PANEL in run_command("gnome-extensions", "list", "--enabled").splitlines():
        raise ValueError("请在扩展管理器停用原版 Input Method Panel 后再启用青柠候选窗")
    if PANEL not in run_command("gnome-extensions", "list").splitlines():
        raise ValueError("GNOME 尚未载入青柠候选窗 请注销并重新登录")
    run_command("gnome-extensions", "enable", PANEL)
    return "青柠候选窗已启用"

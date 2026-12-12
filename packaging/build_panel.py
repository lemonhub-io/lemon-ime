#!/usr/bin/python3
"""Stage the themed version of upstream Kimpanel for the supported GNOME Shell versions."""

import json
from pathlib import Path
import shutil
import sys

source, root = map(Path, sys.argv[1:3])
shell_version = sys.argv[3]
legacy = shell_version == "43"
project = Path(__file__).resolve().parents[1]
uuid = "lemon-panel-legacy@keyboard.local" if legacy else "lemon-panel@keyboard.local"
schema = "local.keyboard.lemon.panel"
destination = root / "usr/share/gnome-shell/extensions" / uuid
destination.mkdir(parents=True)

for name in ("extension.js", "indicator.js", "lib.js", "menu.js"):
    shutil.copyfile(source / name, destination / name)

extension = destination / "extension.js"
script = extension.read_text(encoding="utf-8")
changes = {
    "this.inputpanel = new InputPanel({kimpanel : this});": (
        "this.inputpanel = new InputPanel({kimpanel : this});\n"
        "        this.theme = new CandidateTheme(this.inputpanel.panel, this.settings);"
    ),
    "this.settings.disconnect(this.fontSignal);": (
        "this.settings.disconnect(this.fontSignal);\n"
        "        this.theme.destroy();"
    ),
}
if legacy:
    hook = "const Me = ExtensionUtils.getCurrentExtension();"
    changes[hook] = hook + "\nconst CandidateTheme = Me.imports.theme.CandidateTheme;"
else:
    hook = "import Gio from 'gi://Gio';"
    changes[hook] = hook + "\nimport {CandidateTheme} from './theme.js';"

for original, new in changes.items():
    if script.count(original) != 1:
        raise ValueError(f"Upstream hook changed: {original}")
    script = script.replace(original, new)
extension.write_text(script, encoding="utf-8")

shutil.copyfile(source / "panel.js", destination / "panel.js")
shutil.copyfile(project / "panel/stylesheet.css", destination / "stylesheet.css")
theme = (project / "panel/theme.js").read_text(encoding="utf-8")
if legacy:
    theme = theme.replace("import Gio from 'gi://Gio';", "const {Gio} = imports.gi;")
    theme = theme.replace("export class CandidateTheme", "var CandidateTheme = class CandidateTheme")
    theme = theme.rstrip() + ";\n"
(destination / "theme.js").write_text(theme, encoding="utf-8")

metadata = {
    "uuid": uuid,
    "name": "青柠候选窗",
    "description": "Fcitx5 的 GNOME Wayland 候选窗",
    "shell-version": [shell_version],
    "settings-schema": schema,
    "url": "https://github.com/wengxt/gnome-shell-extension-kimpanel",
}
(destination / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

schemas = root / "usr/share/glib-2.0/schemas"
schemas.mkdir(parents=True, exist_ok=True)
shutil.copyfile(project / "panel" / f"{schema}.gschema.xml", schemas / f"{schema}.gschema.xml")

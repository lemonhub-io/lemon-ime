#!/usr/bin/python3
"""Stage the themed version of upstream Kimpanel for GNOME Shell 46."""

import json
from pathlib import Path
import shutil
import sys

source, root = map(Path, sys.argv[1:])
project = Path(__file__).resolve().parents[1]
uuid = "lemon-panel@keyboard.local"
schema = "local.keyboard.lemon.panel"
destination = root / "usr/share/gnome-shell/extensions" / uuid
destination.mkdir(parents=True)

for name in ("extension.js", "indicator.js", "lib.js", "menu.js"):
    shutil.copyfile(source / name, destination / name)

extension = destination / "extension.js"
script = extension.read_text(encoding="utf-8")
changes = {
    "import Gio from 'gi://Gio';": "import Gio from 'gi://Gio';\nimport {CandidateTheme} from './theme.js';",
    "this.inputpanel = new InputPanel({kimpanel : this});": (
        "this.inputpanel = new InputPanel({kimpanel : this});\n"
        "        this.theme = new CandidateTheme(this.inputpanel.panel, settings);"
    ),
    "this.settings.disconnect(this.fontSignal);": (
        "this.settings.disconnect(this.fontSignal);\n"
        "        this.theme.destroy();"
    ),
}
for original, new in changes.items():
    if script.count(original) != 1:
        raise ValueError(f"Upstream hook changed: {original}")
    script = script.replace(original, new)
extension.write_text(script, encoding="utf-8")

shutil.copyfile(source / "panel.js", destination / "panel.js")
for name in ("stylesheet.css", "theme.js"):
    shutil.copyfile(project / "panel" / name, destination / name)

metadata = {
    "uuid": uuid,
    "name": "青柠候选窗",
    "description": "Fcitx5 的 GNOME Wayland 候选窗",
    "shell-version": ["46"],
    "settings-schema": schema,
    "url": "https://github.com/wengxt/gnome-shell-extension-kimpanel",
}
(destination / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

schemas = root / "usr/share/glib-2.0/schemas"
schemas.mkdir(parents=True)
shutil.copyfile(project / "panel" / f"{schema}.gschema.xml", schemas / f"{schema}.gschema.xml")

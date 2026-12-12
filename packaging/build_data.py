#!/usr/bin/python3
"""Build the Qingning variants from the pinned Rime Ice source."""

import json
from pathlib import Path
import re
import shutil
import sys

import yaml

SOURCE, DESTINATION = map(Path, sys.argv[1:])
PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "app"))
from options import SCHEMES

ORIGINAL_SCHEMES = ("rime_ice", "double_pinyin_flypy", "double_pinyin")
SCHEMA_NAMES = dict(zip(ORIGINAL_SCHEMES, SCHEMES))
SCHEMA_NAMES.update(melt_eng="lemon_english", radical_pinyin="lemon_radicals")
DICTIONARY_NAMES = dict(rime_ice="lemon_words", melt_eng="lemon_english", radical_pinyin="lemon_radicals")


def write_yaml(path, value):
    path.write_text(yaml.safe_dump(value, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")


def read_yaml(filename):
    text = (SOURCE / filename).read_text(encoding="utf-8")
    # Rime's YAML parser accepts literal tabs in unquoted pinned-candidate entries.
    text = re.sub(
        r"^(  - )([a-z]+	[^#\n]+)(.*)$",
        lambda match: match[1] + json.dumps(match[2].rstrip(), ensure_ascii=False) + " " + match[3],
        text, flags=re.MULTILINE,
    )
    return yaml.safe_load(text)


def write_dictionary(source, destination, name):
    text = source.read_text(encoding="utf-8")
    header, end, entries = text.partition("\n...")
    if not end:
        raise ValueError(f"Missing dictionary header terminator in {source}")
    header = re.sub(r"^name:.*$", f"name: {name}", header, count=1, flags=re.MULTILINE)
    header = header.replace("cn_dicts/", "lemon_cn/").replace("en_dicts/", "lemon_en/")
    destination.write_text(header + end + entries, encoding="utf-8")


def update_schema(value, key=None):
    if isinstance(value, dict):
        return {name: update_schema(item, name) for name, item in value.items()}
    if isinstance(value, list):
        return [update_schema(item, key) for item in value]
    if not isinstance(value, str):
        return value
    if key in ("schema_id", "dependencies"):
        return SCHEMA_NAMES.get(value, value)
    if key == "prism":
        return SCHEMA_NAMES.get(value, value)
    if key == "dictionary":
        return DICTIONARY_NAMES.get(value, value)
    if key == "import_preset" and value == "default":
        return "lemon_preset"
    if key == "user_dict":
        return value.replace("en_dicts/", "lemon_en/").replace("custom_phrase_double", "lemon_upstream_double").replace(
            "custom_phrase", "lemon_upstream_phrases"
        )
    if key == "opencc_config" and value == "emoji.json":
        return "lemon_emoji.json"
    if key == "__include":
        return value.replace("default:/", "lemon_preset:/").replace("symbols_caps_v:/", "lemon_symbols_caps:/").replace(
            "symbols_v:/", "lemon_symbols:/"
        )
    if "@*" in value:
        return value.replace("@*", "@*lemon_ice_", 1).replace("@radical_pinyin", "@lemon_radicals")
    if key in ("db", "dbs", "dictionaries"):
        return DICTIONARY_NAMES.get(value, value)
    return value


DESTINATION.mkdir(parents=True, exist_ok=True)
preset = read_yaml("default.yaml")
preset.pop("schema_list")
write_yaml(DESTINATION / "lemon_preset.yaml", preset)

legacy = {}
for original, name in SCHEMA_NAMES.items():
    schema = update_schema(read_yaml(original + ".schema.yaml"))
    if name in SCHEMES:
        schema["schema"]["name"] = SCHEMES[name]
        schema["schema"]["description"] = "青柠输入法 基于雾凇拼音"
        schema["menu"] = {"page_size": 7}
        schema["ascii_composer"] = preset["ascii_composer"]
        schema["engine"]["translators"].insert(0, "lua_translator@*lemon_tools")
        schema["engine"]["translators"].insert(1, "table_translator@lemon_phrases")
        schema["lemon_phrases"] = {
            "dictionary": "",
            "user_dict": "lemon_phrases",
            "db_class": "stabledb",
            "enable_completion": False,
            "enable_sentence": False,
            "initial_quality": 100,
            "comment_format": ["xform/^.*$/快捷短语/"],
        }
        schema["recognizer"]["patterns"]["lemon_tools"] = r"^zz(?:date|time|week|iso|uni[0-9a-f]*|unit-?[0-9]*\.?[0-9]*[a-z]*|)$"
        # Zh, ch and sh differ across full pinyin and the double pinyin layouts.
        # The optional fuzzy rules in the settings therefore only patch full pinyin.
        schema["switches"][3]["states"] = ["符号关", "符号开"]
        # An explicit root patch replaces librime's implicit custom patch.
        schema["__patch"] = [f"lemon_runtime:/{name}?", f"{name}.custom:/patch?"]
        engine = schema["engine"]
        legacy[name] = {
            f"engine/{role}": [
                item.replace("@*", "@") for item in engine[role]
                if not item.startswith("lua_") or item == "lua_translator@*lemon_tools"
            ]
            for role in ("processors", "translators", "filters")
        }
    write_yaml(DESTINATION / f"{name}.schema.yaml", schema)

write_yaml(DESTINATION / "lemon_runtime_legacy.yaml", legacy)

for original, name in DICTIONARY_NAMES.items():
    write_dictionary(SOURCE / f"{original}.dict.yaml", DESTINATION / f"{name}.dict.yaml", name)

for original, name in (("cn_dicts", "lemon_cn"), ("en_dicts", "lemon_en")):
    dest = DESTINATION / name
    dest.mkdir()
    for source in (SOURCE / original).iterdir():
        if source.name.endswith(".dict.yaml"):
            write_dictionary(source, dest / source.name, source.name.removesuffix(".dict.yaml"))
        elif source.suffix == ".txt" and source.name.startswith("cn_en"):
            shutil.copyfile(source, dest / source.name)

for original, name in (("symbols_v", "lemon_symbols"), ("symbols_caps_v", "lemon_symbols_caps")):
    shutil.copyfile(SOURCE / f"{original}.yaml", DESTINATION / f"{name}.yaml")

lua = DESTINATION / "lua"
lua.mkdir()
for source in (SOURCE / "lua").glob("*.lua"):
    value = source.read_text(encoding="utf-8")
    value = value.replace('require("convert_ar_num_to_zh")', 'require("lemon_ice_convert_ar_num_to_zh")')
    value = value.replace("lua/lunar.db", "lua/lemon_ice_lunar.db")
    (lua / f"lemon_ice_{source.name}").write_text(value, encoding="utf-8")
shutil.copyfile(SOURCE / "lua/lunar.db", lua / "lemon_ice_lunar.db")
shutil.copyfile(PROJECT / "engine/lemon_tools.lua", lua / "lemon_tools.lua")
shutil.copyfile(SOURCE / "custom_phrase.txt", DESTINATION / "lemon_upstream_phrases.txt")

opencc = DESTINATION / "opencc"
opencc.mkdir()
for name in ("emoji.txt", "others.txt"):
    shutil.copyfile(SOURCE / "opencc" / name, opencc / f"lemon_{name}")
value = (SOURCE / "opencc/emoji.json").read_text(encoding="utf-8")
(opencc / "lemon_emoji.json").write_text(value.replace('"emoji.txt"', '"lemon_emoji.txt"').replace(
    '"others.txt"', '"lemon_others.txt"'
), encoding="utf-8")

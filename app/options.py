from dataclasses import dataclass

SCHEMES = {
    "lemon_pinyin": "青柠全拼",
    "lemon_flypy": "青柠小鹤双拼",
    "lemon_zrm": "青柠自然码双拼",
}
THEMES = ("跟随系统", "浅色", "深色")
PAGES = (5, 7, 9)


@dataclass
class Options:
    scheme: int = 0
    theme: int = 0
    vertical: bool = False
    page: int = 1
    fuzzy: bool = False
    traditional: bool = False
    shift: bool = True

    def __post_init__(self):
        for name, count in (("scheme", len(SCHEMES)), ("theme", len(THEMES)), ("page", len(PAGES))):
            value = getattr(self, name)
            if type(value) is not int or not 0 <= value < count:
                raise ValueError("设置文件中的选项无效")
        for name in ("vertical", "fuzzy", "traditional", "shift"):
            if type(getattr(self, name)) is not bool:
                raise ValueError("设置文件中的开关无效")

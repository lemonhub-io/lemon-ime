#!/usr/bin/python3
"""Generate Fcitx nine-slice assets at their native pixel size."""

from pathlib import Path
import sys

from PIL import Image, ImageDraw

root = Path(sys.argv[1])
palettes = {
    "light": ("浅色", "#F9FBF7", "#1F2C23", "#D9EFC7", "#164520", "#637463"),
    "dark": ("深色", "#222D26", "#ECF5EA", "#B9E28E", "#142B14", "#AEC2AF"),
}


def tile(size, radius, color, path):
    scale = 4
    image = Image.new("RGBA", (size * scale, size * scale))
    ImageDraw.Draw(image).rounded_rectangle(
        (0, 0, size * scale - 1, size * scale - 1),
        radius=radius * scale, fill=color,
    )
    image.resize((size, size), Image.Resampling.LANCZOS).save(path)


def arrow(direction, color, path):
    image = Image.new("RGBA", (56, 56))
    points = [(32, 16), (20, 28), (32, 40)]
    if direction == "next":
        points = [(56 - x, y) for x, y in points]
    ImageDraw.Draw(image).line(points, fill=color, width=6, joint="curve")
    image.resize((14, 14), Image.Resampling.LANCZOS).save(path)


def margins(section, side, top):
    return f"[{section}]\nLeft={side}\nRight={side}\nTop={top}\nBottom={top}\n\n"


for kind, (name, surface, text, active, active_text, accent) in palettes.items():
    directory = root / f"usr/share/fcitx5/themes/lemon-{kind}"
    directory.mkdir(parents=True)
    tile(21, 7, active, directory / "selection.png")
    for direction in ("prev", "next"):
        arrow(direction, accent, directory / f"{direction}.png")
    # The popup can use a 24-bit X11 visual. Its surface must fill every pixel.
    config = f"""[Metadata]
Name=Qingning {kind.title()}
Name[zh_CN]=青柠{name}
Author=Qingning
Version=1

[InputPanel]
NormalColor={text}
HighlightColor={active_text}
HighlightBackgroundColor={active}
HighlightCandidateColor={active_text}
PageButtonAlignment=Last Candidate

[InputPanel/Background]
Color={surface}

[InputPanel/Highlight]
Image=selection.png

[InputPanel/PrevPage]
Image=prev.png

[InputPanel/NextPage]
Image=next.png

[Menu]
NormalColor={text}
HighlightCandidateColor={active_text}

[Menu/Background]
Color={surface}

[Menu/Highlight]
Image=selection.png

[Menu/Separator]
Color={accent}

"""
    for section, side, top in (
        ("InputPanel/Highlight/Margin", 8, 8),
        ("InputPanel/ContentMargin", 9, 8), ("InputPanel/TextMargin", 9, 7),
        ("InputPanel/PrevPage/ClickMargin", 5, 4), ("InputPanel/NextPage/ClickMargin", 5, 4),
        ("Menu/Highlight/Margin", 8, 8),
        ("Menu/ContentMargin", 8, 8), ("Menu/TextMargin", 10, 6),
    ):
        config += margins(section, side, top)
    (directory / "theme.conf").write_text(config, encoding="utf-8")

icon_path = root / "usr/share/icons/hicolor/128x128/apps/local.keyboard.lemon.png"
icon_path.parent.mkdir(parents=True)
icon = Image.new("RGBA", (256, 256))
draw = ImageDraw.Draw(icon)
draw.rounded_rectangle((9, 9, 247, 247), radius=64, fill="#276342")
draw.rounded_rectangle((20, 15, 236, 222), radius=59, fill="#327C4F")
draw.ellipse((52, 72, 205, 225), fill="#CDEB97")
draw.ellipse((63, 83, 194, 214), fill="#E6F6B7")
for start in (8, 68, 128, 188, 248, 308):
    draw.pieslice((73, 93, 184, 204), start=start, end=start + 48, fill="#8FC454")
draw.ellipse((119, 139, 138, 158), fill="#E6F6B7")
draw.ellipse((132, 43, 194, 71), fill="#A4D067")
icon.resize((128, 128), Image.Resampling.LANCZOS).save(icon_path)

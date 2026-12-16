from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image


PNG_SIZES = (16, 32, 64, 256)
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def generate_icons(source: Path, output_directory: Path) -> list[Path]:
    source = Path(source)
    output_directory = Path(output_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    master = Image.open(source).convert("RGBA")
    if master.size != (1024, 1024):
        contained = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
        fitted = master.copy()
        fitted.thumbnail((832, 832), Image.Resampling.LANCZOS)
        contained.alpha_composite(fitted, ((1024 - fitted.width) // 2, (1024 - fitted.height) // 2))
        master = contained

    outputs: list[Path] = []
    for size in PNG_SIZES:
        target = output_directory / f"icon_{size}.png"
        master.resize((size, size), Image.Resampling.LANCZOS).save(target, format="PNG", optimize=True)
        outputs.append(target)

    ico_path = output_directory / "app.ico"
    master.save(ico_path, format="ICO", sizes=[(size, size) for size in ICO_SIZES])
    outputs.append(ico_path)
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=Path("assets"))
    args = parser.parse_args()
    for path in generate_icons(args.source, args.output):
        print(path)


if __name__ == "__main__":
    main()

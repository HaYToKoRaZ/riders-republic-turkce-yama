"""Instantly revert patched forge archives and disclaimer video back to originals."""
from __future__ import annotations

import json
import shutil
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD_DIR = ROOT / "build"
REVERT_FILES = ["revert_139435.json", "revert_139428.json", "revert_37987.json"]


def revert_one(revert_path: Path) -> None:
    if not revert_path.exists():
        return
    info = json.loads(revert_path.read_text(encoding="utf-8"))
    forge = Path(info["forge"])
    if not forge.exists():
        return
    with forge.open("r+b") as f:
        f.seek(info["idx_entry_off"])
        f.write(struct.pack("<QQI", info["orig_off"], info["orig_file_id"], info["orig_size"]))
        f.seek(info["name_entry_off"])
        f.write(struct.pack("<I", info["orig_raw_size"]))
        f.truncate(info["orig_forge_size"])
    print(f"Geri alindi: {forge.name} [{info['index']}] {info['name']}")


def revert_disclaimer() -> None:
    backup = BUILD_DIR / "disclaimer_orig.webm"
    if not backup.exists():
        return
    dst = ROOT.parent / "videos" / "en" / "disclaimer.webm"
    if dst.parent.exists():
        shutil.copy2(backup, dst)
        print("Geri alindi: videos\\en\\disclaimer.webm")


def main() -> None:
    for name in REVERT_FILES:
        revert_one(BUILD_DIR / name)
    revert_disclaimer()
    print("Orijinal Ingilizce dosyalar geri yuklendi.")


if __name__ == "__main__":
    main()

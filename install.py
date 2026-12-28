"""One-click standalone installer for Riders Republic (v1.34.0) Turkish Patch.

Applies the pre-compiled BPE+Zstd binary localization packages from the `release/`
(or `build/`) folder directly into the user's own `.forge` archives with instant
revert support (`kaldir.bat`). Zero external pip packages required.
"""
from __future__ import annotations

import json
import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REVERT_DIR = ROOT / "build"

TARGETS = [
    ("DataPC_patch_01.forge", 37987, "37987_-_LocalizationPackage_English.data", "revert_37987.json"),
    ("DataPC.forge", 139428, "139428_-_LocalizationPackage_English_Subtitles.data", "revert_139428.json"),
    ("DataPC.forge", 139435, "139435_-_LocalizationPackage_English.data", "revert_139435.json"),
]


def find_game_dir() -> Path:
    if len(sys.argv) > 1:
        p = Path(sys.argv[1]).resolve()
        if p.is_file():
            p = p.parent
        if (p / "DataPC_patch_01.forge").exists() and (p / "DataPC.forge").exists():
            return p
    parent = ROOT.parent
    if (parent / "DataPC_patch_01.forge").exists() and (parent / "DataPC.forge").exists():
        return parent
    raise SystemExit(
        "HATA: Oyun klasoru bulunamadi (DataPC.forge / DataPC_patch_01.forge).\n"
        "Bu klasoru Riders Republic ana dizinine kopyalayin veya oyun yolunu arguman olarak verin."
    )


def find_payload(filename: str) -> Path | None:
    for folder in (ROOT / "release", ROOT / "build"):
        cand = folder / filename
        if cand.exists():
            return cand
    return None


def revert_if_needed(forge_path: Path, revert_path: Path) -> None:
    if not revert_path.exists():
        return
    info = json.loads(revert_path.read_text(encoding="utf-8"))
    with forge_path.open("r+b") as f:
        f.seek(info["idx_entry_off"])
        f.write(struct.pack("<QQI", info["orig_off"], info["orig_file_id"], info["orig_size"]))
        f.seek(info["name_entry_off"])
        f.write(struct.pack("<I", info["orig_raw_size"]))
        f.truncate(info["orig_forge_size"])


def patch_forge_entry(forge_path: Path, index: int, new_data: bytes, revert_path: Path) -> None:
    with forge_path.open("r+b") as f:
        hdr = f.read(64)
        if hdr[:8] != b"scimitar":
            raise ValueError(f"Gecersiz forge dosyasi: {forge_path.name}")
        version = struct.unpack_from("<I", hdr, 9)[0]
        if version != 27:
            raise ValueError(f"Desteklenmeyen forge surumu ({version}, beklenen: 27): {forge_path.name}")
        table_off = struct.unpack_from("<Q", hdr, 13)[0]

        f.seek(table_off + 0x2C)
        _, _, idx_table_off = struct.unpack("<IIQ", f.read(16))
        f.seek(table_off + 0x4C)
        name_table_off = struct.unpack("<Q", f.read(8))[0]

        idx_entry_off = idx_table_off + index * 20
        name_entry_off = name_table_off + index * 192

        f.seek(idx_entry_off)
        orig_off, orig_file_id, orig_size = struct.unpack("<QQI", f.read(20))
        f.seek(name_entry_off)
        orig_raw_size = struct.unpack("<I", f.read(4))[0]
        f.seek(name_entry_off + 0x2C)
        entry_name = f.read(128).split(b"\x00", 1)[0].decode("utf-8", errors="ignore")

        f.seek(0, 2)
        orig_forge_size = f.tell()

        revert_path.parent.mkdir(parents=True, exist_ok=True)
        revert_path.write_text(
            json.dumps(
                {
                    "forge": str(forge_path),
                    "index": index,
                    "name": entry_name,
                    "orig_forge_size": orig_forge_size,
                    "orig_off": orig_off,
                    "orig_file_id": orig_file_id,
                    "orig_size": orig_size,
                    "orig_raw_size": orig_raw_size,
                    "idx_entry_off": idx_entry_off,
                    "name_entry_off": name_entry_off,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        pad = (16 - (orig_forge_size % 16)) % 16
        if pad:
            f.write(b"\x00" * pad)
        new_off = f.tell()
        f.write(new_data)
        new_size = len(new_data)

        f.seek(idx_entry_off)
        f.write(struct.pack("<QQI", new_off, orig_file_id, new_size))
        f.seek(name_entry_off)
        f.write(struct.pack("<I", new_size))
        print(f"  [OK] {forge_path.name} [{index}] {entry_name} ({new_size:,} bayt)")


def install_disclaimer(game_dir: Path) -> None:
    src = find_payload("disclaimer_tr.webm")
    dst = game_dir / "videos" / "en" / "disclaimer.webm"
    if not src or not dst.exists():
        return
    backup = REVERT_DIR / "disclaimer_orig.webm"
    backup.parent.mkdir(parents=True, exist_ok=True)
    if not backup.exists():
        shutil.copy2(dst, backup)
    shutil.copy2(src, dst)
    print(f"  [OK] videos\\en\\disclaimer.webm ({src.stat().st_size:,} bayt)")


def main() -> None:
    game_dir = find_game_dir()
    print(f"Oyun dizini: {game_dir}")

    # 1. Revert prior patch cleanly (reverse order so DataPC.forge truncates accurately)
    for forge_name, _, _, rev_name in reversed(TARGETS):
        revert_if_needed(game_dir / forge_name, REVERT_DIR / rev_name)

    # 2. Verify all required Release binaries exist
    missing = [fn for _, _, fn, _ in TARGETS if find_payload(fn) is None]
    if missing:
        raise SystemExit(
            "HATA: Yama paket dosyalari bulunamadi:\n  - "
            + "\n  - ".join(missing)
            + "\nGitHub Releases sayfasindan son surum paketini indirip 'release\\' klasorune cikartin."
        )

    # 3. Apply all 3 localization packages
    print("Turkce yama uygulaniyor...")
    for forge_name, idx, filename, rev_name in TARGETS:
        payload = find_payload(filename)
        assert payload is not None
        patch_forge_entry(game_dir / forge_name, idx, payload.read_bytes(), REVERT_DIR / rev_name)

    # 4. Install Turkish disclaimer screen if included in release/
    install_disclaimer(game_dir)

    print("\nBASARILI! Riders Republic Turkce yama kuruldu.")
    print("Orijinal Ingilizceye donmek icin 'kaldir.bat' calistirabilirsiniz.")


if __name__ == "__main__":
    main()

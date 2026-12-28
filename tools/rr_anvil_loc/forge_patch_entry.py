"""Safely append a patched entry to a scimitar v27 .forge archive and update its table entry.

Saves the original index/name table record bytes to a small JSON revert file so
the original pointer can be restored instantly without modifying any other entry.
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

FORGE_PATH = Path(r"g:\CrackGame\Riders Republic\DataPC_patch_01.forge")
NEW_DATA_PATH = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\build\37987_-_LocalizationPackage_English.data")
REVERT_JSON = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\build\revert_37987.json")
TARGET_INDEX = 37987


def patch_forge_entry(forge_path: Path, index: int, new_data: bytes, revert_path: Path):
    with forge_path.open("r+b") as f:
        hdr = f.read(64)
        assert hdr[:8] == b"scimitar", f"Unexpected magic: {hdr[:8]!r}"
        version = struct.unpack_from("<I", hdr, 9)[0]
        assert version == 27, f"Unexpected forge version: {version}"
        table_off = struct.unpack_from("<Q", hdr, 13)[0]

        f.seek(table_off)
        num_entries, _ = struct.unpack("<II", f.read(8))
        assert 0 <= index < num_entries, f"Index {index} out of range"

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

        print(f"Target [{index}] {entry_name!r}")
        print(f"  old: off=0x{orig_off:09X} sz={orig_size} raw={orig_raw_size} file_id=0x{orig_file_id:016X}")

        # Save original table record for instant revert
        f.seek(0, 2)
        orig_forge_size = f.tell()
        if not revert_path.exists():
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
            print(f"  saved revert info -> {revert_path}")

        # Append new data aligned to 16 bytes
        pad = (16 - (orig_forge_size % 16)) % 16
        if pad:
            f.write(b"\x00" * pad)
        new_off = f.tell()
        f.write(new_data)
        new_size = len(new_data)

        # Update index table (20 bytes) and name table raw_size (4 bytes)
        f.seek(idx_entry_off)
        f.write(struct.pack("<QQI", new_off, orig_file_id, new_size))
        f.seek(name_entry_off)
        f.write(struct.pack("<I", new_size))

        print(f"  new: off=0x{new_off:09X} sz={new_size} raw={new_size} (appended +{pad + new_size} bytes)")


def main():
    new_data = NEW_DATA_PATH.read_bytes()
    patch_forge_entry(FORGE_PATH, TARGET_INDEX, new_data, REVERT_JSON)


if __name__ == "__main__":
    main()

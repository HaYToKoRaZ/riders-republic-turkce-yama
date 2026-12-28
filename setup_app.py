"""Riders Republic v1.34.0 — Standalone Single-File Turkish Patch Installer/Uninstaller.

Bundles the compiled binary localization payloads inside a single executable via PyInstaller
(`sys._MEIPASS`), so end users need zero Python installation and zero extra files.
"""
from __future__ import annotations

import json
import shutil
import struct
import sys
from pathlib import Path

GAME_VERSION = "v1.34.0"
PATCH_VERSION = "v1.0.0"
APP_NAME = f"Riders Republic ({GAME_VERSION}) — Türkçe Yama ({PATCH_VERSION})"
AUTHOR = "HaYTooL (korazhayto@gmail.com)"

TARGETS = [
    ("DataPC_patch_01.forge", 37987, "37987_-_LocalizationPackage_English.data", "revert_37987.json"),
    ("DataPC.forge", 139428, "139428_-_LocalizationPackage_English_Subtitles.data", "revert_139428.json"),
    ("DataPC.forge", 139435, "139435_-_LocalizationPackage_English.data", "revert_139435.json"),
]


def resource_path(filename: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    for cand in (base / "payload" / filename, base / "release" / filename, base / "build" / filename):
        if cand.exists():
            return cand
    return base / filename


def is_game_dir(p: Path) -> bool:
    return (p / "DataPC.forge").exists() and (p / "DataPC_patch_01.forge").exists()


def detect_or_ask_game_dir() -> Path | None:
    exe_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    for cand in (exe_dir, exe_dir.parent, Path.cwd()):
        if is_game_dir(cand):
            return cand

    # Try native Windows folder picker
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        selected = filedialog.askdirectory(title="Riders Republic oyun klasörünü seçin")
        root.destroy()
        if selected:
            p = Path(selected)
            if is_game_dir(p):
                return p
            print(f"\n[HATA] Seçilen klasörde DataPC.forge / DataPC_patch_01.forge bulunamadı:\n  {p}")
            return None
    except Exception:
        pass

    raw = input("\nRiders Republic oyun klasörü yolunu yapıştırın: ").strip().strip('"')
    if raw:
        p = Path(raw)
        if is_game_dir(p):
            return p
    print("\n[HATA] Geçerli Riders Republic oyun klasörü bulunamadı.")
    return None


def backup_dir(game_dir: Path) -> Path:
    return game_dir / "_rr_tr_backup"


def revert_one(forge_path: Path, revert_path: Path) -> bool:
    if not revert_path.exists() or not forge_path.exists():
        return False
    info = json.loads(revert_path.read_text(encoding="utf-8"))
    with forge_path.open("r+b") as f:
        f.seek(info["idx_entry_off"])
        f.write(struct.pack("<QQI", info["orig_off"], info["orig_file_id"], info["orig_size"]))
        f.seek(info["name_entry_off"])
        f.write(struct.pack("<I", info["orig_raw_size"]))
        f.truncate(info["orig_forge_size"])
    print(f"  [GERİ ALINDI] {forge_path.name} [{info['index']}] {info['name']}")
    return True


def patch_one(forge_path: Path, index: int, new_data: bytes, revert_path: Path) -> None:
    with forge_path.open("r+b") as f:
        hdr = f.read(64)
        if hdr[:8] != b"scimitar":
            raise ValueError(f"Geçersiz forge dosyası: {forge_path.name}")
        version = struct.unpack_from("<I", hdr, 9)[0]
        if version != 27:
            raise ValueError(f"Desteklenmeyen oyun sürümü (forge v{version}, beklenen: v27): {forge_path.name}")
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


def do_install(game_dir: Path) -> None:
    bdir = backup_dir(game_dir)
    # Revert previous install cleanly in reverse order
    for forge_name, _, _, rev_name in reversed(TARGETS):
        revert_one(game_dir / forge_name, bdir / rev_name)

    print("\nTürkçe yama uygulanıyor...")
    for forge_name, idx, filename, rev_name in TARGETS:
        src = resource_path(filename)
        if not src.exists():
            raise FileNotFoundError(f"Paket içeriği eksik: {filename}")
        patch_one(game_dir / forge_name, idx, src.read_bytes(), bdir / rev_name)

    # Opening warning screen
    vid_src = resource_path("disclaimer_tr.webm")
    vid_dst = game_dir / "videos" / "en" / "disclaimer.webm"
    vid_bak = bdir / "disclaimer_orig.webm"
    if vid_src.exists() and vid_dst.exists():
        bdir.mkdir(parents=True, exist_ok=True)
        if not vid_bak.exists():
            shutil.copy2(vid_dst, vid_bak)
        shutil.copy2(vid_src, vid_dst)
        print(f"  [OK] videos\\en\\disclaimer.webm ({vid_src.stat().st_size:,} bayt)")

    print("\nTAMAMLANDI! Riders Republic Türkçe yama başarıyla kuruldu.")
    print("İstediğiniz zaman bu programı tekrar açıp [2] ile orijinal İngilizceye dönebilirsiniz.")


def do_uninstall(game_dir: Path) -> None:
    bdir = backup_dir(game_dir)
    print("\nOrijinal İngilizceye dönülüyor...")
    reverted = 0
    for forge_name, _, _, rev_name in reversed(TARGETS):
        if revert_one(game_dir / forge_name, bdir / rev_name):
            reverted += 1

    vid_bak = bdir / "disclaimer_orig.webm"
    vid_dst = game_dir / "videos" / "en" / "disclaimer.webm"
    if vid_bak.exists() and vid_dst.parent.exists():
        shutil.copy2(vid_bak, vid_dst)
        print("  [GERİ ALINDI] videos\\en\\disclaimer.webm")
        reverted += 1

    if reverted == 0:
        print("  Bu klasörde kaldırılacak kurulu bir yama kaydı bulunamadı.")
    else:
        print("\nTAMAMLANDI! Oyun orijinal İngilizce hâline döndürüldü.")


def main() -> None:
    print("=" * 60)
    print(f"  {APP_NAME}")
    print(f"  Yapımcı: {AUTHOR}")
    print("  Not: Ücretsizdir. Oyunun orijinal .forge dosyaları silinmez.")
    print("=" * 60)

    game_dir = detect_or_ask_game_dir()
    if not game_dir:
        input("\nÇıkmak için Enter'a basın...")
        return

    print(f"\nOyun klasörü: {game_dir}")
    print("\n  [1] Türkçe Yama Kur")
    print("  [2] Yama Kaldır (Orijinal İngilizceye Dön)")
    print("  [0] Çıkış")

    choice = input("\nSeçiminiz (1/2/0): ").strip()
    try:
        if choice == "1":
            do_install(game_dir)
        elif choice == "2":
            do_uninstall(game_dir)
        elif choice == "0":
            return
        else:
            print("Geçersiz seçim.")
    except PermissionError:
        print("\n[HATA] Dosya kullanımda! Lütfen Riders Republic oyununu tamamen kapatıp tekrar deneyin.")
    except Exception as exc:
        print(f"\n[HATA] {exc}")

    input("\nÇıkmak için Enter'a basın...")


if __name__ == "__main__":
    main()

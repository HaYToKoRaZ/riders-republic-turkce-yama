# rr-anvil-loc

Standalone, zero-dependency Python 3.14+/3.15 CLI toolkit for inspecting, unpacking (Zstd), decoding, patching, and repacking **Ubisoft AnvilNext 2.0** (`scimitar` v27) `LocalizationPackage` archives (`0xD28389B5` / `CompressedLocalizationData`).

> **Legal note:** No proprietary game files are included in this repository.

## Requirements
- Python 3.14+ (uses built-in `compression.zstd`; zero external pip packages required).

## Tools
- `rr_loc.py` — Inspect/extract `.forge` v27 archives and unpack Zstd `.data` files.
- `rr_loc_codec.py` — Decode `CompressedLocalizationData` (`0xD28389B5`) strings to JSON/TXT (based on the open-source `RainbowForge` specification).
- `rr_loc_patch.py` — Patch selected strings from a JSON translation map, rebuild `stringEndPos` / `loc_ptrs`, compress with Zstd, write exact `Adler32(seed=0)` chunk checksums, and verify round-trip accuracy.
- `forge_patch_entry.py` — Safely append a patched `.data` entry to a `.forge` v27 archive and save revert metadata.
- `revert_forge.py` — Instantly restore the archive pointer and size from revert metadata.

## Quick Start
```bash
python rr_loc.py inspect DataPC_patch_01.forge --filter localiz
python rr_loc_codec.py
python rr_loc_patch.py
python forge_patch_entry.py
# To revert:
python revert_forge.py
```

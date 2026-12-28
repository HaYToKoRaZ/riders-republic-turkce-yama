"""Exact Python port of AnvilNext 2.0 CompressedLocalizationData (0xD28389B5)
based on open-source RainbowForge specification, adapted for Riders Republic v1.34.0 (Zstd).
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

DEC_PATH = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\extracted\LocalizationPackage_English_patch01.dec")
OUT_JSON = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\extracted\english_clean.json")
OUT_TXT = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\extracted\english_clean.txt")


def read_u16_be(buf: bytes, off: int) -> int:
    return struct.unpack_from(">H", buf, off)[0]


def read_u32_be(buf: bytes, off: int) -> int:
    return struct.unpack_from(">I", buf, off)[0]


def parse_compressed_loc(data: bytes):
    h = data.find(b"\xB5\x89\x83\xD2")
    if h == -1:
        raise ValueError("CompressedLocalizationData magic (0xD28389B5) not found")
    # Header:
    #   h+0: u32 LE magic (B5 89 83 D2)
    #   h+4: u32 LE dataLength
    #   h+8: u16 BE pivot (0x00FE = 254)
    #   h+10: u16 BE numDictionaryEntries (0x1164 = 4452)
    data_len = struct.unpack_from("<I", data, h + 4)[0]
    pivot = read_u16_be(data, h + 8)
    num_dict = read_u16_be(data, h + 10)
    pos = h + 12

    # Dictionary: num_dict * (u16 LE char, u16 LE nextIdx) — note byteswapped on use!
    dictionary = []
    for _ in range(num_dict):
        c, nxt = struct.unpack_from("<HH", data, pos)
        # Convert from raw file order (RainbowForge reads LE then byteswaps == BE!)
        c_be = ((c & 0xFF) << 8) | (c >> 8)
        nxt_be = ((nxt & 0xFF) << 8) | (nxt >> 8)
        dictionary.append((c_be, nxt_be))
        pos += 4

    num_locs = read_u16_be(data, pos)
    pos += 2

    loc_ptrs = []
    for _ in range(num_locs):
        lid = read_u32_be(data, pos)
        str_pos = read_u32_be(data, pos + 4)
        len_pos = read_u32_be(data, pos + 8)
        loc_ptrs.append((lid, str_pos, len_pos))
        pos += 12

    num_strings = (loc_ptrs[0][2] - loc_ptrs[0][1])  # diagnostic
    print(f"h=0x{h:X} data_len=0x{data_len:X} pivot={pivot} (0x{pivot:04X}) num_dict={num_dict} num_locs={num_locs}")
    print(f"pos after loc_ptrs = 0x{pos:X}, loc_ptrs[0..2] = {[(hex(a), hex(b), hex(c)) for a,b,c in loc_ptrs[:3]]}")

    num_strings = (loc_ptrs[0][1] - loc_ptrs[0][2]) // 4
    print(f"num_strings = {num_strings}")

    string_metas = []
    string_lengths = []
    last_end = 0
    for _ in range(num_strings):
        meta = read_u16_be(data, pos)
        end_pos = read_u16_be(data, pos + 2)
        pos += 4
        if end_pos < last_end:
            last_end = 0
        string_metas.append(meta)
        string_lengths.append(end_pos - last_end)
        last_end = end_pos

    print(f"pos after lengths = 0x{pos:X} (expected body start ~0x17627)")

    ext_off = (0xFFFFFF01 * pivot) & 0xFFFF
    strings = []
    for i in range(num_strings):
        ln = string_lengths[i]
        raw = data[pos : pos + ln]
        pos += ln
        strings.append(decompress_one(pivot, ext_off, dictionary, raw))

    print(f"pos after strings = 0x{pos:X} (file len = 0x{len(data):X})")
    return {
        "h": h,
        "pivot": pivot,
        "num_dict": num_dict,
        "num_locs": num_locs,
        "loc_ptrs": loc_ptrs,
        "metas": string_metas,
        "strings": strings,
        "dictionary": dictionary,
    }


def decompress_one(pivot: int, ext_off: int, dictionary, buf: bytes) -> str:
    out = []
    idx = 0
    n = len(buf)
    stack = []
    while idx < n:
        dp = buf[idx]
        if dp >= pivot:
            if dp == 0xFF:
                if idx + 3 > n:
                    break
                dp = (buf[idx + 1] << 8) | buf[idx + 2]
                nxt_pos = idx + 3
            else:
                if idx + 2 > n:
                    break
                dp = (ext_off + ((dp << 8) | buf[idx + 1])) & 0xFFFF
                nxt_pos = idx + 2
        else:
            nxt_pos = idx + 1

        di = (dp + 1) & 0xFFFF
        while True:
            while True:
                if di >= len(dictionary):
                    ch = 0
                    break
                ch, nxt = dictionary[di]
                if nxt == 0:
                    break
                stack.append(ch)
                di = nxt
            out.append(chr(ch))
            if not stack:
                break
            di = stack.pop()
        idx = nxt_pos
    return "".join(out)


def main():
    data = DEC_PATH.read_bytes()
    pkg = parse_compressed_loc(data)
    strs = pkg["strings"]
    print(f"\nDecoded {len(strs)} strings!")
    print("First 15 non-empty strings:")
    shown = 0
    for i, s in enumerate(strs):
        if s:
            print(f"  [{i:5d}] meta=0x{pkg['metas'][i]:04X}: {s!r}")
            shown += 1
            if shown >= 15:
                break

    OUT_JSON.write_text(
        json.dumps(
            [{"idx": i, "meta": pkg["metas"][i], "text": s} for i, s in enumerate(strs)],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    OUT_TXT.write_text("\n".join(f"[{i}] {s}" for i, s in enumerate(strs)), encoding="utf-8")

    # Search for Main Menu & Settings!
    print("\n=== MAIN MENU / SETTINGS / UI SEARCH ===")
    for kw in ["MAIN MENU", "SETTINGS", "OPTIONS", "AUDIO", "GRAPHICS", "CONTROLS", "LANGUAGE", "QUIT", "RESUME", "CONTINUE", "PLAY", "RIDERS REPUBLIC", "BACK"]:
        hits = [(i, s) for i, s in enumerate(strs) if s.strip().upper() == kw]
        if not hits:
            hits = [(i, s) for i, s in enumerate(strs) if kw in s.upper() and len(s) < 60]
        print(f"  {kw:16s}: {len(hits):4d} hits  sample={hits[:3]}")


if __name__ == "__main__":
    main()

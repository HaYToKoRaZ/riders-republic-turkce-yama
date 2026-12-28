"""rr_loc.py — Zero-dependency CLI tool for AnvilNext 2.0 (scimitar v27) localization files.

Commands:
  inspect <forge> [--filter TEXT]       List entries in a .forge v27 archive.
  extract-entry <forge> <idx> <out.bin> Extract raw .data entry by index.
  unpack-zstd <in.bin> <out.dec>        Decompress Zstd chunks inside a scimitar .data file.
  dump-dict <in.dec> <out.json>         Dump the CompressedLocalizationData (0xD28389B5) dictionary.
  diagnose <in.dec>                     Print format diagnostics and token/table statistics.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from collections import Counter
from compression import zstd
from pathlib import Path

CHUNK_MAGIC = b"\x33\xAA\xFB\x57"
ZSTD_MAGIC = b"\x28\xB5\x2F\xFD"
LOC_CLASS_ID = 0xD28389B5


def read_forge_entries(forge_path: Path):
    with forge_path.open("rb") as f:
        hdr = f.read(64)
        if hdr[:8] != b"scimitar":
            raise ValueError(f"Unsupported magic: {hdr[:8]!r}")
        version = struct.unpack_from("<I", hdr, 9)[0]
        table_off = struct.unpack_from("<Q", hdr, 13)[0]

        f.seek(table_off)
        num_entries, _ = struct.unpack("<II", f.read(8))
        f.seek(table_off + 0x2C)
        _, _, idx_table_off = struct.unpack("<IIQ", f.read(16))
        f.seek(table_off + 0x4C)
        name_table_off = struct.unpack("<Q", f.read(8))[0]

        f.seek(idx_table_off)
        idx_table = f.read(num_entries * 20)
        f.seek(name_table_off)
        name_table = f.read(num_entries * 192)

    entries = []
    for i in range(num_entries):
        nb = name_table[i * 192 : (i + 1) * 192]
        if len(nb) < 192:
            break
        raw_size = struct.unpack_from("<I", nb, 0)[0]
        name = nb[0x2C:0xAC].split(b"\x00", 1)[0].decode("utf-8", errors="ignore")
        if i * 20 + 20 <= len(idx_table):
            data_off, file_id, data_size = struct.unpack_from("<QQI", idx_table, i * 20)
        else:
            data_off, file_id, data_size = 0, 0, 0
        entries.append((i, name, data_off, data_size, raw_size, file_id))
    return version, entries


def cmd_inspect(args):
    ver, entries = read_forge_entries(Path(args.forge))
    kw = (args.filter or "").lower()
    hits = [e for e in entries if not kw or kw in e[1].lower()]
    print(f"Archive: {Path(args.forge).name} (v{ver}, total={len(entries)}, matched={len(hits)})")
    for idx, name, off, dsz, rsz, _ in hits[: args.limit]:
        print(f"  [{idx:6d}] off=0x{off:09X} sz={dsz:9d} raw={rsz:9d}  {name}")
    if len(hits) > args.limit:
        print(f"  ... ({len(hits) - args.limit} more)")


def cmd_extract_entry(args):
    forge_path = Path(args.forge)
    _, entries = read_forge_entries(forge_path)
    idx = args.index
    if idx < 0 or idx >= len(entries):
        raise SystemExit(f"Index {idx} out of range (0..{len(entries)-1})")
    _, name, off, dsz, _, _ = entries[idx]
    with forge_path.open("rb") as f:
        f.seek(off)
        blob = f.read(dsz)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(blob)
    print(f"Extracted [{idx}] {name} ({len(blob)} bytes) -> {out}")


def find_zstd_frames(raw: bytes) -> list[int]:
    positions = []
    pos = 0
    while True:
        idx = raw.find(ZSTD_MAGIC, pos)
        if idx == -1:
            break
        positions.append(idx)
        pos = idx + 1
    return positions


def cmd_unpack_zstd(args):
    raw = Path(args.inp).read_bytes()
    hdr2_off = raw.find(CHUNK_MAGIC, 1)
    if hdr2_off == -1:
        raise SystemExit("Second scimitar chunk header not found.")
    # Header after 0x33 0xAA 0xFB 0x57 (15-byte base + chunk table of (u32 uncomp, u32 comp))
    chunks = find_zstd_frames(raw)
    if not chunks:
        raise SystemExit("No Zstd frames found.")
    # Parse table entries from hdr2+0x13: pair of LE uint32 (uncomp_sz, comp_sz)
    dec_parts = []
    table_pos = hdr2_off + 0x13
    for i, start in enumerate(chunks):
        uncomp_sz, comp_sz = struct.unpack_from("<II", raw, table_pos + i * 8)
        frame = raw[start : start + comp_sz]
        part = zstd.decompress(frame)
        if len(part) != uncomp_sz:
            print(f"  [warn] chunk {i}: expected {uncomp_sz}, got {len(part)}")
        dec_parts.append(part)
        print(f"  chunk {i}: off=0x{start:X} comp={comp_sz} -> uncomp={len(part)}")
    full = b"".join(dec_parts)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(full)
    print(f"Decompressed total: {len(full)} bytes -> {out}")


def load_loc_dict(data: bytes):
    class_id, payload_size = struct.unpack_from("<II", data, 0x49)
    if class_id != LOC_CLASS_ID:
        raise ValueError(f"Expected class_id 0x{LOC_CLASS_ID:08X}, got 0x{class_id:08X}")
    dict_count, ver = struct.unpack_from("<HH", data, 0x52)
    dict_off = 0x56
    pairs = [struct.unpack_from("<HH", data, dict_off + i * 4) for i in range(dict_count)]
    cache: dict[int, str] = {0: ""}

    def expand(idx: int, depth: int = 0) -> str:
        if idx in cache:
            return cache[idx]
        if depth > 40 or idx >= dict_count:
            return f"<{idx:X}>"
        b, a = pairs[idx]
        if a == 0:
            res = chr(b)
        elif idx >= 0x265 and (a & 0xFF) == 0 and b < 0x100:
            res = chr(a | b)
        else:
            res = expand(a, depth + 1) + expand(b, depth + 1)
        cache[idx] = res
        return res

    tokens = [expand(i) for i in range(dict_count)]
    return dict_count, ver, payload_size, pairs, tokens


def cmd_dump_dict(args):
    data = Path(args.inp).read_bytes()
    dict_count, ver, payload_size, pairs, tokens = load_loc_dict(data)
    out_obj = {
        "class_id": f"0x{LOC_CLASS_ID:08X}",
        "dict_count": dict_count,
        "version": ver,
        "payload_size": payload_size,
        "entries": [
            {"id": i, "b": pairs[i][0], "a": pairs[i][1], "text": tokens[i]}
            for i in range(min(dict_count, 0x270))
        ],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(out_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Dumped {len(out_obj['entries'])} dictionary entries -> {out}")


def cmd_diagnose(args):
    data = Path(args.inp).read_bytes()
    dict_count, ver, payload_size, pairs, tokens = load_loc_dict(data)
    body_start = 0x17628
    body = data[body_start:]
    print(f"File size: {len(data)} (0x{len(data):X})")
    print(f"Header payload check: 0x51 + 0x{payload_size:X} = 0x{0x51 + payload_size:X}")
    print(f"Dict: count={dict_count} (0x{dict_count:X}), ver={ver}")
    print(f"Body: start=0x{body_start:X}, size={len(body)} (0x{len(body):X})")

    # Count entries in 0..0x264 referencing >= 0x265
    cross_refs = [(i, b, a) for i, (b, a) in enumerate(pairs[:0x265]) if a >= 0x265 or b >= 0x265]
    print(f"Cross-refs in 0..0x264 -> >=0x265: {len(cross_refs)}")

    # Count non-ASCII chars appearing in tokens 0x01..0x264
    non_ascii = [(i, tokens[i]) for i in range(1, 0x265) if any(ord(ch) > 127 for ch in tokens[i])]
    print(f"Tokens in 0x01..0x264 containing non-ASCII: {len(non_ascii)}")
    for i, t in non_ascii[:10]:
        print(f"  0x{i:03X}: {t!r}  (b=0x{pairs[i][0]:04X}, a=0x{pairs[i][1]:04X})")

    # Top byte frequency in body
    cnt = Counter(body)
    print("Top 10 raw bytes in body:", [(f"0x{k:02X}", v) for k, v in cnt.most_common(10)])


def main():
    p = argparse.ArgumentParser(description="rr-anvil-loc CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("inspect")
    pi.add_argument("forge")
    pi.add_argument("--filter", default="")
    pi.add_argument("--limit", type=int, default=50)
    pi.set_defaults(func=cmd_inspect)

    pe = sub.add_parser("extract-entry")
    pe.add_argument("forge")
    pe.add_argument("index", type=int)
    pe.add_argument("out")
    pe.set_defaults(func=cmd_extract_entry)

    pu = sub.add_parser("unpack-zstd")
    pu.add_argument("inp")
    pu.add_argument("out")
    pu.set_defaults(func=cmd_unpack_zstd)

    pd = sub.add_parser("dump-dict")
    pd.add_argument("inp")
    pd.add_argument("out")
    pd.set_defaults(func=cmd_dump_dict)

    pg = sub.add_parser("diagnose")
    pg.add_argument("inp")
    pg.set_defaults(func=cmd_diagnose)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

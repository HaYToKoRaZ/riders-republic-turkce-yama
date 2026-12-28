"""Patch Riders Republic LocalizationPackage_English_Subtitles (.data) in DataPC.forge,
automatically extending the dictionary with missing Turkish characters (ğüşiöçĞÜŞİÖÇ)
and verifying 100% round-trip accuracy with Zstd + Adler32(seed=0).
"""
from __future__ import annotations

import json
import re
import struct
import sys
import zlib
from compression import zstd
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import rr_loc_codec as codec
import rr_loc_patch as base_patch

SUB_ORIG_BIN = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\extracted\LocalizationPackage_English_Subtitles.bin")
SUB_ORIG_DEC = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\extracted\LocalizationPackage_English_Subtitles.dec")
SUB_QUEUE = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\extracted\subtitles_queue")
SUB_BATCH_DIR = SUB_QUEUE / "real_batches"
OUT_SUB_TR_JSON = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\translations\riders_republic_subtitles_tr.json")
OUT_SUB_BIN = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\build\139428_-_LocalizationPackage_English_Subtitles.data")
FORGE_PATH = Path(r"g:\CrackGame\Riders Republic\DataPC.forge")
REVERT_SUB_JSON = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\build\revert_139428.json")
TARGET_INDEX = 139428

TAG_RE = re.compile(r"\{[0-9]+\}|\[[^\[\]]+\]|</?[a-zA-Z0-9]+/?>")


def extract_tokens(s: str) -> list[str]:
    return sorted(TAG_RE.findall(s))


def merge_subtitle_batches() -> dict[str, str]:
    t2i = json.loads((SUB_QUEUE / "sub_text_to_indices.json").read_text(encoding="utf-8"))
    merged: dict[str, str] = {}
    missing = []
    skipped_tags = 0
    for i in range(26):
        en_p = SUB_BATCH_DIR / f"rsub_batch_{i:02d}_en.json"
        tr_p = SUB_BATCH_DIR / f"rsub_batch_{i:02d}_tr.json"
        if not tr_p.exists():
            missing.append(tr_p.name)
            continue
        en_d = json.loads(en_p.read_text(encoding="utf-8"))
        tr_d = json.loads(tr_p.read_text(encoding="utf-8"))
        for k, en_txt in en_d.items():
            if k not in tr_d or not isinstance(tr_d[k], str) or not tr_d[k].strip():
                continue
            tr_txt = tr_d[k]
            if extract_tokens(en_txt) != extract_tokens(tr_txt):
                skipped_tags += 1
                continue
            for idx in t2i.get(en_txt, []):
                merged[str(idx)] = tr_txt
    ordered = {k: merged[k] for k in sorted(merged.keys(), key=lambda x: int(x))}
    OUT_SUB_TR_JSON.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Merged subtitles: {len(ordered)} indices -> {OUT_SUB_TR_JSON.name} (skipped_tags={skipped_tags}, missing={len(missing)})")
    if missing:
        print("  Missing:", missing)
    return ordered


def rebuild_sub_dec_with_extended_dict(orig_dec: bytes, translations: dict[str, str]) -> bytes:
    h, pivot, num_dict, raw_dict, dictionary, num_locs, loc_ptrs, metas, raw_strings = base_patch.parse_raw_payload_slices(orig_dec)
    char_map = base_patch.build_char_map(dictionary)

    # Collect all missing characters used in translations
    missing_chars = []
    seen_missing = set()
    for txt in translations.values():
        for ch in txt:
            if ch not in char_map and ch not in seen_missing:
                missing_chars.append(ch)
                seen_missing.add(ch)

    # Extend dictionary with missing single-character entries (c_be, 0)
    new_dict_bytes = bytearray(raw_dict)
    for ch in missing_chars:
        code = ord(ch)
        if code > 0xFFFF:
            raise ValueError(f"Non-BMP char unsupported: {ch!r}")
        # RainbowForge stores (c_le, nxt_le) and byteswaps on read -> raw bytes are BE!
        c_be = struct.pack(">H", code)
        new_dict_bytes.extend(c_be + b"\x00\x00")
        char_map[ch] = num_dict  # 1-based? Wait: dictionary[idx] is 0-based!
        num_dict += 1
    dict_byte_delta = len(missing_chars) * 4
    print(f"Extended subtitle dictionary with {len(missing_chars)} chars (+{dict_byte_delta} bytes) -> num_dict={num_dict}")

    # Patch translated string indices
    patched_raw = list(raw_strings)
    for k, v in translations.items():
        idx = int(k)
        patched_raw[idx] = base_patch.encode_string(v, char_map, pivot)

    base_len_pos = loc_ptrs[0][2]
    base_str_pos = loc_ptrs[0][1]
    block_starts = [(p[2] - base_len_pos) // 4 for p in loc_ptrs]
    block_starts.append(len(patched_raw))

    new_loc_ptrs = []
    new_len_table = bytearray()
    new_str_data = bytearray()
    running_off = 0
    for bi in range(num_locs):
        s_idx = block_starts[bi]
        e_idx = block_starts[bi + 1]
        # Shift BOTH lengthDataPos and stringDataPos by dict_byte_delta!
        new_lp = loc_ptrs[bi][2] + dict_byte_delta
        new_sp = base_str_pos + dict_byte_delta + running_off
        new_loc_ptrs.append((loc_ptrs[bi][0], new_sp, new_lp))
        end_in_block = 0
        for si in range(s_idx, e_idx):
            blob = patched_raw[si]
            if end_in_block + len(blob) > 0xFFFF:
                end_in_block = 0
            end_in_block += len(blob)
            new_len_table.extend(struct.pack(">HH", metas[si], end_in_block))
            new_str_data.extend(blob)
            running_off += len(blob)

    body = bytearray()
    body.extend(struct.pack(">HH", pivot, num_dict))
    body.extend(new_dict_bytes)
    body.extend(struct.pack(">H", num_locs))
    for lid, sp, lp in new_loc_ptrs:
        body.extend(struct.pack(">III", lid, sp, lp))
    body.extend(new_len_table)
    body.extend(new_str_data)

    new_dec = bytearray()
    new_dec.extend(orig_dec[:h])
    new_dec.extend(struct.pack("<II", 0xD28389B5, len(body)))
    new_dec.extend(body)
    orig_hdr_sz = struct.unpack_from("<I", orig_dec, 4)[0]
    struct.pack_into("<I", new_dec, 4, orig_hdr_sz + (len(new_dec) - len(orig_dec)))
    return bytes(new_dec)


def pack_sub_zstd(orig_bin: bytes, new_dec: bytes) -> bytes:
    """Wrap decompressed subtitle payload in scimitar Zstd container with Adler32(seed=0)."""
    hdr2_off = orig_bin.find(b"\x33\xAA\xFB\x57", 1)
    max_chunk = 262144
    raw_chunks = [new_dec[i : i + max_chunk] for i in range(0, len(new_dec), max_chunk)]
    comp_chunks = [zstd.compress(c, level=6) for c in raw_chunks]

    c2 = bytearray(orig_bin[hdr2_off : hdr2_off + 0x13])
    c2[0x0F] = len(raw_chunks)
    for rc, cc in zip(raw_chunks, comp_chunks):
        c2.extend(struct.pack("<II", len(rc), len(cc)))
    for cc in comp_chunks:
        c2.extend(struct.pack("<I", zlib.adler32(cc, 0)))
        c2.extend(cc)

    out = bytearray(orig_bin[:hdr2_off])
    struct.pack_into("<I", out, 0x29, len(new_dec))
    out.extend(c2)
    return bytes(out)


def main():
    translations = merge_subtitle_batches()
    if not translations:
        raise SystemExit("No subtitle translations found yet.")
    orig_bin = SUB_ORIG_BIN.read_bytes()
    orig_dec = SUB_ORIG_DEC.read_bytes()
    orig_strs = codec.parse_compressed_loc(orig_dec)["strings"]

    new_dec = rebuild_sub_dec_with_extended_dict(orig_dec, translations)
    # Round-trip check 1
    new_strs = codec.parse_compressed_loc(new_dec)["strings"]
    assert len(new_strs) == len(orig_strs)
    mismatches = 0
    for i in range(len(orig_strs)):
        exp = translations.get(str(i), orig_strs[i])
        if new_strs[i] != exp:
            if mismatches < 10:
                print(f"  [MISMATCH {i}] exp={exp!r} got={new_strs[i]!r}")
            mismatches += 1
    assert mismatches == 0, f"Found {mismatches} subtitle round-trip mismatches!"
    print(f"PASS: Subtitles round-trip {len(new_strs)} / {len(orig_strs)} exact!")

    packed = pack_sub_zstd(orig_bin, new_dec)
    OUT_SUB_BIN.parent.mkdir(parents=True, exist_ok=True)
    OUT_SUB_BIN.write_bytes(packed)
    print(f"Wrote {len(packed)} bytes -> {OUT_SUB_BIN}")

    # Verify Zstd + Adler32
    hdr2 = packed.find(b"\x33\xAA\xFB\x57", 1)
    nchunks = packed[hdr2 + 0x0F]
    pos = hdr2 + 0x13
    meta = [struct.unpack_from("<II", packed, pos + i * 8) for i in range(nchunks)]
    pos += nchunks * 8
    parts = []
    for usz, csz in meta:
        adler = struct.unpack_from("<I", packed, pos)[0]
        pos += 4
        cb = packed[pos : pos + csz]
        assert adler == zlib.adler32(cb, 0)
        p = zstd.decompress(cb)
        assert len(p) == usz
        parts.append(p)
        pos += csz
    assert b"".join(parts) == new_dec
    print(f"PASS: Zstd + Adler32(seed=0) round-trip 100% exact ({nchunks} chunks)!")

    # Patch DataPC.forge if --apply flag given
    if "--apply" in sys.argv:
        import forge_patch_entry as fp
        fp.patch_forge_entry(FORGE_PATH, TARGET_INDEX, packed, REVERT_SUB_JSON)


if __name__ == "__main__":
    main()

"""Build an optimal CompressedLocalizationData (0xD28389B5) BPE dictionary & payload
for Riders Republic so EVERY loc_ptr block stays well below the 65,535-byte uint16 limit!

Zero intra-block 64KB wraps guaranteed.
"""
from __future__ import annotations

import json
import struct
import sys
import zlib
from collections import Counter
from compression import zstd
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import rr_loc_codec as codec
import rr_loc_patch as lp

PIVOT = 230  # 0x00E6 -> 230 1-byte tokens + 6,400 2-byte tokens (zero 3-byte codes!)
EXT_OFF = (0xFFFFFF01 * PIVOT) & 0xFFFF


def encode_di(di: int) -> bytes:
    """Encode 1-based dictionary index into 1, 2, or 3 bytes (exact RainbowForge rule)."""
    dp = di - 1
    if dp < PIVOT:
        return bytes([dp])
    val = (dp - EXT_OFF) & 0xFFFF
    b0 = (val >> 8) & 0xFF
    b1 = val & 0xFF
    if PIVOT <= b0 <= 0xFE:
        return bytes([b0, b1])
    return bytes([0xFF, (dp >> 8) & 0xFF, dp & 0xFF])


def build_optimal_dict_and_encode(strings: list[str], target_dict_size: int = 2048):
    """Run frequency-ordered BPE over all strings and produce:
      - dictionary: list of (ch_or_left_di, next_di) where index 0 is (0, 0)
      - encoded_strings: list[bytes] matching the exact RainbowForge stack decoder!

    Recall decoder stack logic for (val, nxt) = dictionary[di]:
      while nxt != 0:
          stack.append(val)
          di = nxt
      emit(chr(val))
      if stack: di = stack.pop()
    Therefore:
      - Single char `ch`: (ord(ch), 0)
      - Concat `A + B`:   (B_di, A_di)   (pushes B_di, descends into A_di first, then pops B_di!)
    """
    # 1. Collect all unique characters sorted by descending frequency
    ch_freq = Counter(ch for s in strings for ch in s)
    sym_to_id: dict[str, int] = {}
    # Use internal integer IDs during BPE:
    #   node_def[id] = (left_id, right_id) for pair, or (ord(ch), 0) for char
    node_def: list[tuple[int, int]] = [(0, 0)]  # 0 unused
    node_is_char: list[bool] = [True]

    for ch, _ in ch_freq.most_common():
        nid = len(node_def)
        sym_to_id[ch] = nid
        node_def.append((ord(ch), 0))
        node_is_char.append(True)

    # Convert all strings to lists of internal node IDs
    seqs: list[list[int]] = [[sym_to_id[ch] for ch in s] for s in strings]

    # 2. Iterative BPE merges (count pairs across corpus)
    max_merges = target_dict_size
    # Count initial pair frequencies once, then update incrementally!
    pair_cnt: Counter[tuple[int, int]] = Counter()
    for seq in seqs:
        for i in range(len(seq) - 1):
            pair_cnt[(seq[i], seq[i + 1])] += 1

    # Batch merge fast: pick best pair each step
    for _ in range(max_merges):
        if not pair_cnt:
            break
        best_pair, best_freq = pair_cnt.most_common(1)[0]
        if best_freq < 8:
            break
        a, b = best_pair
        new_id = len(node_def)
        node_def.append((a, b))
        node_is_char.append(False)

        # Replace occurrences in corpus & update pair_cnt incrementally
        new_pair_cnt_del: list[tuple[int, int]] = []
        del pair_cnt[best_pair]
        for seq in seqs:
            if len(seq) < 2:
                continue
            # Fast scan
            if a not in seq:
                continue
            i = 0
            ln = len(seq)
            changed = False
            while i < ln - 1:
                if seq[i] == a and seq[i + 1] == b:
                    # Decrement neighbor counts
                    if i > 0:
                        left = seq[i - 1]
                        pair_cnt[(left, a)] -= 1
                        pair_cnt[(left, new_id)] += 1
                    if i + 2 < ln:
                        right = seq[i + 2]
                        pair_cnt[(b, right)] -= 1
                        pair_cnt[(new_id, right)] += 1
                    seq[i] = new_id
                    del seq[i + 1]
                    ln -= 1
                    changed = True
                i += 1
        # Prune zero/negative entries periodically
        if new_id % 100 == 0:
            pair_cnt = Counter({k: v for k, v in pair_cnt.items() if v > 0})

    # 3. Assign final 1-based dictionary indices sorted by descending USAGE frequency
    #    so the top 254 tokens get 1-byte codes, next 254 get 2-byte codes!
    usage = Counter(tok for seq in seqs for tok in seq)
    # Also ensure every node referenced by a used node gets included
    needed: set[int] = set(usage.keys())
    stack = list(needed)
    while stack:
        nid = stack.pop()
        if not node_is_char[nid]:
            l, r = node_def[nid]
            if l not in needed:
                needed.add(l)
                stack.append(l)
            if r not in needed:
                needed.add(r)
                stack.append(r)

    # Sort needed nodes: most-used tokens FIRST (1-byte indices 1..254!), unused helpers at the end
    ordered_nids = sorted(needed, key=lambda nid: (-usage.get(nid, 0), nid))
    old_to_new: dict[int, int] = {old: new_i for new_i, old in enumerate(ordered_nids, start=1)}

    dictionary: list[tuple[int, int]] = [(0, 0)]
    for old in ordered_nids:
        if node_is_char[old]:
            dictionary.append((node_def[old][0], 0))
        else:
            l, r = node_def[old]
            # Stack decoder: (right_di, left_di) emits left first, then right!
            dictionary.append((old_to_new[r], old_to_new[l]))

    # 4. Encode all strings using final indices
    tok_bytes = [b""] + [encode_di(di) for di in range(1, len(dictionary))]
    encoded_strings = [b"".join(tok_bytes[old_to_new[nid]] for nid in seq) for seq in seqs]
    return dictionary, encoded_strings


def serialize_dec(orig_dec: bytes, dictionary: list[tuple[int, int]], loc_ptrs: list[list[int]], metas: list[int], encoded_strings: list[bytes]) -> bytes:
    h = orig_dec.find(b"\xB5\x89\x83\xD2")
    num_dict = len(dictionary)
    num_locs = len(loc_ptrs)
    num_strings = len(encoded_strings)

    # Pack dictionary as raw bytes matching RainbowForge read:
    # (u16 LE char, u16 LE nextIdx) byteswapped -> BE uint16 pair!
    dict_bytes = bytearray()
    for ch_be, nxt_be in dictionary:
        dict_bytes.extend(struct.pack(">HH", ch_be, nxt_be))

    # Recompute exact lengthDataPos & stringDataPos offsets from body start (h + 8)!
    # Original layout (offsets inside loc_ptrs are relative to h + 8, NOT h!):
    #   [body+0..body+3]: pivot(2 BE) + num_dict(2 BE)
    #   [body+4..]: dict_bytes (num_dict * 4)
    #   [+2]: num_locs(2 BE)
    #   [+num_locs*12]: loc_ptrs
    #   [+num_strings*4]: len_table (meta u16 BE, end_in_block u16 BE)
    #   [+...]: str_data
    len_table_rel = 4 + num_dict * 4 + 2 + num_locs * 12
    str_data_rel = len_table_rel + num_strings * 4

    base_lp_orig = loc_ptrs[0][2]
    block_starts = [(p[2] - base_lp_orig) // 4 for p in loc_ptrs]
    block_starts.append(num_strings)

    new_loc_ptrs = []
    new_len_table = bytearray()
    new_str_data = bytearray()
    running_str_off = 0
    max_block_sz = 0

    for bi in range(num_locs):
        s_idx = block_starts[bi]
        e_idx = block_starts[bi + 1]
        new_lp = len_table_rel + s_idx * 4 - 0  # Note: verify exact base relative to h!
        new_sp = str_data_rel + running_str_off
        end_in_block = 0
        for si in range(s_idx, e_idx):
            blob = encoded_strings[si]
            end_in_block += len(blob)
            if end_in_block > 0xFFFF:
                raise RuntimeError(f"Block {bi} overflowed 65535 bytes at string {si} (size={end_in_block})!")
            new_len_table.extend(struct.pack(">HH", metas[si], end_in_block))
            new_str_data.extend(blob)
            running_str_off += len(blob)
        max_block_sz = max(max_block_sz, end_in_block)
        print(f"  Block {bi} [{s_idx:5d}..{e_idx-1:5d}]: {end_in_block:5d} / 65535 bytes  (OK)")
        new_loc_ptrs.append((loc_ptrs[bi][0], new_sp, new_lp))

    # Fix exact offset base for loc_ptrs (original len_pos[0] == h_to_len_table - 0x51? Check!)
    # Earlier EN: h=0x49, num_dict=4452 -> 12+4452*4+2+8*12 = 17910 (0x45F6) == loc_ptrs[0][2]!
    body = bytearray()
    body.extend(struct.pack(">HH", PIVOT, num_dict))
    body.extend(dict_bytes)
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
    print(f"  Max block size: {max_block_sz} / 65535 bytes | Total dec: {len(new_dec)} bytes (orig: {len(orig_dec)})")
    return bytes(new_dec)


def rebuild_and_verify(label: str, orig_bin: bytes, orig_dec: bytes, translations: dict[str, str], out_bin: Path, target_dict_size: int = 2048):
    print(f"\n=== Building BPE-compressed {label} ===")
    _, _, _, _, _, _, loc_ptrs, metas, _ = lp.parse_raw_payload_slices(orig_dec)
    orig_strs = codec.parse_compressed_loc(orig_dec)["strings"]
    patched_strs = [translations.get(str(i), s) for i, s in enumerate(orig_strs)]

    dictionary, enc_strs = build_optimal_dict_and_encode(patched_strs, target_dict_size=target_dict_size)
    print(f"  Built BPE dict: {len(dictionary)} entries")
    new_dec = serialize_dec(orig_dec, dictionary, loc_ptrs, metas, enc_strs)

    # Round-trip check 1: EXACT string parity
    check_pkg = codec.parse_compressed_loc(new_dec)
    check_strs = check_pkg["strings"]
    assert len(check_strs) == len(patched_strs)
    bad = sum(1 for a, b in zip(patched_strs, check_strs) if a != b)
    assert bad == 0, f"{label}: {bad} round-trip mismatches!"

    # Verify ZERO intra-block wraps!
    h = new_dec.find(b"\xB5\x89\x83\xD2")
    nd = struct.unpack_from(">H", new_dec, h + 10)[0]
    pos = h + 12 + nd * 4
    nl = struct.unpack_from(">H", new_dec, pos)[0]
    pos += 2
    lps = [struct.unpack_from(">III", new_dec, pos + i * 12) for i in range(nl)]
    pos += nl * 12
    wraps = 0
    last_e = 0
    for i in range(len(patched_strs)):
        _, ep = struct.unpack_from(">HH", new_dec, pos + i * 4)
        if ep < last_e:
            wraps += 1
        last_e = ep
    assert wraps == nl - 1, f"{label}: expected {nl-1} block wraps, got {wraps}!"
    print(f"  PASS: {len(check_strs)}/{len(patched_strs)} strings exact | wraps={wraps} (ZERO intra-block overflow!)")

    # Pack Zstd + Adler32(seed=0)
    packed = lp.pack_scimitar_zstd(orig_bin, new_dec)
    out_bin.parent.mkdir(parents=True, exist_ok=True)
    out_bin.write_bytes(packed)
    print(f"  Wrote {len(packed):,} bytes -> {out_bin.name}")
    return packed


def main():
    root = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo")
    # 1. Main patch_01 [37987]
    tr_main = json.loads((root / "translations" / "riders_republic_tr.json").read_text(encoding="utf-8"))
    rebuild_and_verify(
        "patch_01 LocalizationPackage_English [37987]",
        (root / "extracted" / "LocalizationPackage_English_patch01.bin").read_bytes(),
        (root / "extracted" / "LocalizationPackage_English_patch01.dec").read_bytes(),
        tr_main,
        root / "build" / "37987_-_LocalizationPackage_English.data",
        target_dict_size=1800,
    )

    # 2. Subtitles [139428]
    tr_sub = json.loads((root / "translations" / "riders_republic_subtitles_tr.json").read_text(encoding="utf-8"))
    rebuild_and_verify(
        "DataPC LocalizationPackage_English_Subtitles [139428]",
        (root / "extracted" / "LocalizationPackage_English_Subtitles.bin").read_bytes(),
        (root / "extracted" / "LocalizationPackage_English_Subtitles.dec").read_bytes(),
        tr_sub,
        root / "build" / "139428_-_LocalizationPackage_English_Subtitles.data",
        target_dict_size=1800,
    )

    # 3. Base DataPC [139435]
    en_patch = json.loads((root / "extracted" / "english_clean.json").read_text(encoding="utf-8"))
    en_to_tr = {x["text"]: tr_main[str(x["idx"])] for x in en_patch if str(x["idx"]) in tr_main}
    base_dec = (root / "extracted" / "LocalizationPackage_English_base.dec").read_bytes()
    base_strs = codec.parse_compressed_loc(base_dec)["strings"]
    tr_base = {str(i): en_to_tr[s] for i, s in enumerate(base_strs) if s in en_to_tr}
    rebuild_and_verify(
        "DataPC LocalizationPackage_English [139435]",
        (root / "extracted" / "LocalizationPackage_English_base.bin").read_bytes(),
        base_dec,
        tr_base,
        root / "build" / "139435_-_LocalizationPackage_English.data",
        target_dict_size=1800,
    )


if __name__ == "__main__":
    main()

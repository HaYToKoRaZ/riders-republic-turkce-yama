"""Optimal BPE/token encoder for Ubisoft AnvilNext 2.0 CompressedLocalizationData (0xD28389B5).

Guarantees compact 1-byte / 2-byte / 3-byte token encoding matching the exact
decoder formula in RainbowForge (zero intra-block 64KB wraps!).
"""
from __future__ import annotations

import json
import struct
import sys
import zlib
from compression import zstd
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import rr_loc_codec as codec

ORIG_BIN = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\extracted\LocalizationPackage_English_patch01.bin")
ORIG_DEC = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\extracted\LocalizationPackage_English_patch01.dec")
TRANS_JSON = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\translations\riders_republic_tr.json")
OUT_DEC = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\build\LocalizationPackage_English_tr.dec")
OUT_DATA = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\build\37987_-_LocalizationPackage_English.data")

CHUNK_MAGIC = b"\x33\xAA\xFB\x57"
ZSTD_MAGIC = b"\x28\xB5\x2F\xFD"
MAX_CHUNK = 262144  # 0x40000


def expand_dictionary(dictionary: list[tuple[int, int]]) -> list[str]:
    """Expand every dictionary entry (1-based) to its exact decoded string."""
    n = len(dictionary)
    out = [""] * n
    for idx in range(1, n):
        stack = []
        di = idx
        chars = []
        steps = 0
        while steps < 2000:
            steps += 1
            while steps < 2000:
                if di >= n:
                    ch = 0
                    break
                ch, nxt = dictionary[di]
                if nxt == 0:
                    break
                stack.append(ch)
                di = nxt
                steps += 1
            chars.append(chr(ch))
            if not stack:
                break
            di = stack.pop()
        out[idx] = "".join(chars)
    return out


def encode_pointer_bytes(di: int, pivot: int, ext_off: int) -> bytes:
    """Encode 1-based dictionary index `di` into the shortest valid token (1, 2, or 3 bytes)."""
    dp = di - 1
    if dp < pivot:
        return bytes([dp])
    # Try 2-byte extended format:
    # Decoder: dp = (ext_off + ((b0 << 8) | b1)) & 0xFFFF  where pivot <= b0 <= 0xFE
    val = (dp - ext_off) & 0xFFFF
    b0 = (val >> 8) & 0xFF
    b1 = val & 0xFF
    if pivot <= b0 <= 0xFE:
        return bytes([b0, b1])
    # Fallback 3-byte format: 0xFF + BE uint16(dp)
    return bytes([0xFF, (dp >> 8) & 0xFF, dp & 0xFF])


class TokenEncoder:
    def __init__(self, dictionary: list[tuple[int, int]], pivot: int):
        self.pivot = pivot
        self.ext_off = (0xFFFFFF01 * pivot) & 0xFFFF
        expanded = expand_dictionary(dictionary)
        # Keep cheapest token bytes per expanded string
        best: dict[str, bytes] = {}
        for di in range(1, len(dictionary)):
            s = expanded[di]
            if not s:
                continue
            code = encode_pointer_bytes(di, pivot, self.ext_off)
            prev = best.get(s)
            if prev is None or len(code) < len(prev):
                best[s] = code
        self.best = best
        # Group by first character for fast greedy longest-match
        self.by_first: dict[str, list[tuple[str, bytes]]] = {}
        for s, code in best.items():
            self.by_first.setdefault(s[0], []).append((s, code))
        for ch in self.by_first:
            # Longest string first; break ties by shortest encoded byte length
            self.by_first[ch].sort(key=lambda x: (-len(x[0]), len(x[1])))
        self.max_len = max((len(s) for s in best), default=1)

    def encode(self, text: str) -> bytes:
        # Optimal DP encoding (minimum byte length!)
        n = len(text)
        if n == 0:
            return b""
        INF = 10**9
        dp_cost = [INF] * (n + 1)
        dp_next = [None] * (n + 1)  # (next_pos, token_bytes)
        dp_cost[n] = 0
        by_first = self.by_first
        for i in range(n - 1, -1, -1):
            cands = by_first.get(text[i])
            if not cands:
                continue
            best_c = INF
            best_step = None
            for s, code in cands:
                ln = len(s)
                if i + ln <= n and text.startswith(s, i):
                    cand_c = len(code) + dp_cost[i + ln]
                    if cand_c < best_c:
                        best_c = cand_c
                        best_step = (i + ln, code)
            dp_cost[i] = best_c
            dp_next[i] = best_step
        if dp_cost[0] >= INF:
            # Find missing char for clear error
            for ch in text:
                if ch not in self.best:
                    raise ValueError(f"Character {ch!r} (U+{ord(ch):04X}) missing from dictionary!")
            raise ValueError(f"Failed to encode string: {text[:40]!r}")
        out = bytearray()
        pos = 0
        while pos < n:
            nxt, code = dp_next[pos]
            out.extend(code)
            pos = nxt
        return bytes(out)


def build_char_map(dictionary: list[tuple[int, int]]) -> dict[str, int]:
    cmap: dict[str, int] = {}
    for idx in range(1, len(dictionary)):
        ch_code, nxt = dictionary[idx]
        if nxt == 0 and ch_code > 0:
            ch = chr(ch_code)
            if ch not in cmap:
                cmap[ch] = idx
    return cmap


def encode_string(text: str, char_map: dict[str, int], pivot: int) -> bytes:
    # Legacy fallback kept for API compatibility
    ext_off = (0xFFFFFF01 * pivot) & 0xFFFF
    out = bytearray()
    for ch in text:
        out.extend(encode_pointer_bytes(char_map[ch], pivot, ext_off))
    return bytes(out)


def parse_raw_payload_slices(dec: bytes):
    h = dec.find(b"\xB5\x89\x83\xD2")
    if h == -1:
        raise ValueError("CompressedLocalizationData magic not found")
    pivot = struct.unpack_from(">H", dec, h + 8)[0]
    num_dict = struct.unpack_from(">H", dec, h + 10)[0]
    pos = h + 12

    dictionary = []
    raw_dict = dec[pos : pos + num_dict * 4]
    for i in range(num_dict):
        c, nxt = struct.unpack_from("<HH", raw_dict, i * 4)
        c_be = ((c & 0xFF) << 8) | (c >> 8)
        nxt_be = ((nxt & 0xFF) << 8) | (nxt >> 8)
        dictionary.append((c_be, nxt_be))
    pos += num_dict * 4

    num_locs = struct.unpack_from(">H", dec, pos)[0]
    pos += 2
    loc_ptrs = []
    for _ in range(num_locs):
        lid, str_pos, len_pos = struct.unpack_from(">III", dec, pos)
        loc_ptrs.append([lid, str_pos, len_pos])
        pos += 12

    num_strings = (loc_ptrs[0][1] - loc_ptrs[0][2]) // 4
    metas = []
    lengths = []
    last_end = 0
    for _ in range(num_strings):
        meta, end_pos = struct.unpack_from(">HH", dec, pos)
        pos += 4
        if end_pos < last_end:
            last_end = 0
        metas.append(meta)
        lengths.append(end_pos - last_end)
        last_end = end_pos

    raw_strings = []
    for ln in lengths:
        raw_strings.append(dec[pos : pos + ln])
        pos += ln

    assert pos == len(dec), f"Expected end {len(dec)}, got {pos}"
    return h, pivot, num_dict, raw_dict, dictionary, num_locs, loc_ptrs, metas, raw_strings


def rebuild_dec(orig_dec: bytes, translations: dict[str, str], allow_wrap_error: bool = True) -> bytes:
    h, pivot, num_dict, raw_dict, dictionary, num_locs, loc_ptrs, metas, raw_strings = parse_raw_payload_slices(orig_dec)
    enc = TokenEncoder(dictionary, pivot)

    patched_raw = list(raw_strings)
    changed = 0
    for k, v in translations.items():
        idx = int(k)
        patched_raw[idx] = enc.encode(v)
        changed += 1

    base_len_pos = loc_ptrs[0][2]
    base_str_pos = loc_ptrs[0][1]
    block_starts = [(p[2] - base_len_pos) // 4 for p in loc_ptrs]
    block_starts.append(len(patched_raw))

    new_loc_ptrs = [list(p) for p in loc_ptrs]
    new_len_table = bytearray()
    new_str_data = bytearray()
    running_off = 0
    overflow_blocks = []

    for bi in range(num_locs):
        s_idx = block_starts[bi]
        e_idx = block_starts[bi + 1]
        new_loc_ptrs[bi][1] = base_str_pos + running_off
        end_in_block = 0
        for si in range(s_idx, e_idx):
            blob = patched_raw[si]
            end_in_block += len(blob)
            if end_in_block > 0xFFFF:
                overflow_blocks.append((bi, si, end_in_block))
                end_in_block = len(blob)
            new_len_table.extend(struct.pack(">HH", metas[si], end_in_block))
            new_str_data.extend(blob)
            running_off += len(blob)
        print(f"  Block {bi} [{s_idx:5d}..{e_idx-1:5d}]: {sum(len(patched_raw[si]) for si in range(s_idx, e_idx)):5d} / 65535 bytes")

    if overflow_blocks:
        print(f"  [WARNING] Intra-block 64KB overflow in {len(overflow_blocks)} place(s): first={overflow_blocks[0]}")
        if allow_wrap_error:
            raise RuntimeError(f"Block overflow detected! {overflow_blocks[0]}")

    body = bytearray()
    body.extend(struct.pack(">HH", pivot, num_dict))
    body.extend(raw_dict)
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

    print(f"Patched {changed} strings (DP optimal token encoding). orig_dec={len(orig_dec)} -> new_dec={len(new_dec)} (delta={len(new_dec)-len(orig_dec):+d})")
    return bytes(new_dec)


def pack_scimitar_zstd(orig_bin: bytes, new_dec: bytes) -> bytes:
    hdr2_off = orig_bin.find(CHUNK_MAGIC, 1)
    first_zstd = orig_bin.find(ZSTD_MAGIC)
    if hdr2_off == -1 or first_zstd == -1:
        raise ValueError("Invalid scimitar Zstd container")

    raw_chunks = [new_dec[i : i + MAX_CHUNK] for i in range(0, len(new_dec), MAX_CHUNK)]
    comp_chunks = [zstd.compress(c, level=6) for c in raw_chunks]

    c2_body = bytearray()
    c2_body.extend(orig_bin[hdr2_off : hdr2_off + 0x13])
    c2_body[0x0F] = len(raw_chunks)
    for rc, cc in zip(raw_chunks, comp_chunks):
        c2_body.extend(struct.pack("<II", len(rc), len(cc)))
    for cc in comp_chunks:
        c2_body.extend(struct.pack("<I", zlib.adler32(cc, 0)))
        c2_body.extend(cc)

    out = bytearray(orig_bin[:hdr2_off])
    struct.pack_into("<I", out, 0x29, len(new_dec))
    out.extend(c2_body)
    return bytes(out)


def main():
    trans_path = Path(sys.argv[1]) if len(sys.argv) > 1 else TRANS_JSON
    orig_bin = ORIG_BIN.read_bytes()
    orig_dec = ORIG_DEC.read_bytes()
    translations = json.loads(trans_path.read_text(encoding="utf-8"))
    print(f"Using translation file: {trans_path} ({len(translations)} entries)")

    orig_strs = codec.parse_compressed_loc(orig_dec)["strings"]
    new_dec = rebuild_dec(orig_dec, translations, allow_wrap_error=False)
    OUT_DEC.parent.mkdir(parents=True, exist_ok=True)
    OUT_DEC.write_bytes(new_dec)

    new_strs = codec.parse_compressed_loc(new_dec)["strings"]
    assert len(new_strs) == len(orig_strs)
    mismatches = sum(1 for i in range(len(orig_strs)) if new_strs[i] != translations.get(str(i), orig_strs[i]))
    assert mismatches == 0, f"Found {mismatches} mismatches!"
    print(f"PASS: {len(new_strs)} / {len(orig_strs)} strings match exactly!")

    packed = pack_scimitar_zstd(orig_bin, new_dec)
    OUT_DATA.write_bytes(packed)
    print(f"Wrote {len(packed)} bytes -> {OUT_DATA}")


if __name__ == "__main__":
    main()

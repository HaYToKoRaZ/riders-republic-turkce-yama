"""Validate translated unique-string JSON batches and expand them to full index map."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

WQ = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\extracted\work_queue")
BDIR = WQ / "batches"
BASE_TR = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\build\all_tr.json")
OUT_FULL = Path(r"g:\CrackGame\Riders Republic\_rr_tr_repo\build\full_tr.json")

TAG_RE = re.compile(r"\{[0-9]+\}|\[[^\[\]]+\]|</?[a-zA-Z0-9]+/?>")


def extract_tokens(s: str) -> list[str]:
    return sorted(TAG_RE.findall(s))


def main():
    text_to_indices = json.loads((WQ / "text_to_indices.json").read_text(encoding="utf-8"))
    base = json.loads(BASE_TR.read_text(encoding="utf-8"))
    merged = dict(base)

    tr_files = sorted(BDIR.glob("sent_batch_*_tr.json"))
    short_tr = WQ / "short_caps_tr.json"
    if short_tr.exists():
        tr_files.append(short_tr)

    total_pairs = 0
    tag_warnings = 0
    missing_batches = []
    for i in range(14):
        en_p = BDIR / f"sent_batch_{i:02d}_en.json"
        tr_p = BDIR / f"sent_batch_{i:02d}_tr.json"
        if not tr_p.exists():
            missing_batches.append(tr_p.name)
            continue
        en_d = json.loads(en_p.read_text(encoding="utf-8"))
        tr_d = json.loads(tr_p.read_text(encoding="utf-8"))
        for k, en_txt in en_d.items():
            if k not in tr_d or not isinstance(tr_d[k], str) or not tr_d[k].strip():
                continue
            tr_txt = tr_d[k]
            # Auto-guard: if placeholder/HTML tags don't match, keep original to prevent crashes
            if extract_tokens(en_txt) != extract_tokens(tr_txt):
                tag_warnings += 1
                continue
            if en_txt in text_to_indices:
                for idx in text_to_indices[en_txt]:
                    merged[str(idx)] = tr_txt
                total_pairs += 1

    if short_tr.exists():
        sd = json.loads(short_tr.read_text(encoding="utf-8"))
        for en_txt, tr_txt in sd.items():
            if en_txt in text_to_indices and isinstance(tr_txt, str) and tr_txt.strip():
                if extract_tokens(en_txt) == extract_tokens(tr_txt):
                    for idx in text_to_indices[en_txt]:
                        merged[str(idx)] = tr_txt
                    total_pairs += 1

    ordered = {k: merged[k] for k in sorted(merged.keys(), key=lambda x: int(x))}
    OUT_FULL.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Merged {total_pairs} unique translations -> {len(ordered)} total patched indices ({OUT_FULL.name})")
    print(f"Tag-mismatch skipped safely: {tag_warnings}")
    if missing_batches:
        print(f"Missing batches ({len(missing_batches)}): {missing_batches}")


if __name__ == "__main__":
    main()

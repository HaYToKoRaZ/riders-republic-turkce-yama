"""Merge one or more phase translation JSON files into a single JSON map."""
import json
import sys
from pathlib import Path

if len(sys.argv) < 3:
    print("Usage: python merge_translations.py <out.json> <in1.json> [in2.json ...]")
    sys.exit(1)

out_path = Path(sys.argv[1])
merged: dict[str, str] = {}
for src in sys.argv[2:]:
    p = Path(src)
    data = json.loads(p.read_text(encoding="utf-8"))
    merged.update(data)
    print(f"  + {p.name}: {len(data)} entries (total={len(merged)})")

out_path.parent.mkdir(parents=True, exist_ok=True)
ordered = {k: merged[k] for k in sorted(merged.keys(), key=lambda x: int(x))}
out_path.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Wrote {len(ordered)} merged entries -> {out_path}")

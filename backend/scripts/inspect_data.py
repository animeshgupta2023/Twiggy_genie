import json
from pathlib import Path

data_dir = Path("data")

for path in sorted(data_dir.rglob("*")):
    if path.is_file():
        print(f"FILE: {path} ({path.stat().st_size:,} bytes)")

print("\n--- README ---")
for readme in data_dir.rglob("README*"):
    print(readme.read_text(encoding="utf-8")[:3000])

print("\n--- SAMPLE JSON RECORDS ---")
for jf in sorted(data_dir.rglob("*.json")):
    raw = json.loads(jf.read_text(encoding="utf-8"))
    print(f"\n[{jf.name}] type={type(raw).__name__}, len={len(raw)}")
    if isinstance(raw, list) and raw:
        print(json.dumps(raw[0], indent=2, ensure_ascii=False))
    elif isinstance(raw, dict):
        first_key = next(iter(raw))
        print(f"Top keys: {list(raw.keys())}")
        print(json.dumps({first_key: raw[first_key][:1] if isinstance(raw[first_key], list) else raw[first_key]}, indent=2, ensure_ascii=False))
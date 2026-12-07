from pathlib import Path
root=Path(__file__).resolve().parents[1]
required=["README.md","docs/00-product-requirements.md","docs/01-system-architecture.md","docs/diagrams/01-platform-architecture.mmd","backend/app/main.py","frontend/src/main.ts","docker-compose.yml"]
missing=[p for p in required if not (root/p).exists()]
if missing: raise SystemExit(f"Missing required files: {missing}")
print(f"Project structure OK: {len(list(root.rglob('*')))} filesystem entries")

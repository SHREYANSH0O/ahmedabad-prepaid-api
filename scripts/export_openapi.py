import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.main import app

with open("openapi.json", "w", encoding="utf-8") as output:
    json.dump(app.openapi(), output, indent=2, ensure_ascii=False)
print(f"Wrote OpenAPI spec to openapi.json ({len(app.openapi()['paths'])} paths)")

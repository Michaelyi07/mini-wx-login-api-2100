"""Export the OpenAPI snippet for POST /api/mini/auth/login.

Usage:  python scripts/export_openapi.py > docs/openapi_snippet.json
(deterministic output of app.openapi(), trimmed to this ticket's endpoint)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.main import create_app  # noqa: E402


def main() -> None:
    spec = create_app().openapi()
    snippet = {
        "openapi": spec["openapi"],
        "info": spec["info"],
        "paths": {p: spec["paths"][p] for p in spec["paths"] if "login" in p or p == "/healthz"},
        "components": {
            k: v for k, v in spec.get("components", {}).items()
            if any("Login" in name or "Error" in name for name in v)
        },
    }
    json.dump(snippet, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()

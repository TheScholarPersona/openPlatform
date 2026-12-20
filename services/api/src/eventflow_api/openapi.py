"""Write the OpenAPI document for the typed web client: ``python -m eventflow_api.openapi [path]``.

No database is needed; the application is built but not started.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from .main import create_app
from .settings import Settings

DEFAULT_PATH = Path("apps/web/src/api/openapi.json")


def document() -> dict[str, Any]:
    settings = Settings(database_url="postgresql://openapi.invalid/none", allowed_origins=("http://localhost:3000",),
                        cookie_secure=False)
    return create_app(settings, listen=False).openapi()


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {target}")


if __name__ == "__main__":
    main()

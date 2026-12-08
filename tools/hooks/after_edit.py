"""Claude Code PostToolUse hook: after an edit to decision code or settings, say what must be regenerated."""

from __future__ import annotations

import json
import sys

WATCH = ("/src/uo/world/", "/src/uo/validation/", "/src/uo/renewal/", "/src/uo/oracles/", "/src/uo/lab/", "/configs/")


def main() -> int:
    path = (json.load(sys.stdin).get("tool_input") or {}).get("file_path", "")
    if any(w in path for w in WATCH):
        print(
            "Decision code or settings changed: run `uv run pytest -q` and `uv run uo dev`; if the hash moved, "
            "run `uv run uo readme` and commit results/dev.json, README.md and docs/charts with the change."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Claude Code PreToolUse hook: the repository's hard rules, checked before a coding agent acts.

Exit 2 blocks the tool call; the message on stderr says why. See AGENTS.md for the invariants.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GENERATED = {"README.md"}
GENERATED_DIRS = ("docs/charts/",)
FROZEN = {"results/heldout.json", "results/heldout.lock", "results/heldout_claims.json"}
DECISIONS = (
    "src/uo/validation/policy.py",
    "src/uo/renewal/pricing.py",
    "src/uo/validation/oracle.py",
    "src/uo/renewal/oracle.py",
)
SECRET = re.compile(
    r"(sk-ant-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----|amqps?://[^:\s]+:[^@\s]{6,}@(?!localhost))"
)
PII_LOG = re.compile(r"\b(log(ger)?\.(info|warning|error|debug)|print)\([^\n]*\b(text|surname|birth|declared)\b")


def check(event: dict, root: Path = ROOT) -> str | None:
    tool = event.get("tool_name", "")
    args = event.get("tool_input", {}) or {}
    if tool in ("Edit", "Write", "MultiEdit"):
        path = Path(args.get("file_path", ""))
        try:
            rel = path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            return f"{path} is outside the repository"
        if rel in GENERATED or rel.startswith(GENERATED_DIRS):
            return f"{rel} is generated: edit docs/README.template.md or src/uo/lab/report.py, then `uv run uo readme`"
        if rel in FROZEN:
            return f"{rel} is the held-out record and must not be edited"
        if rel == "configs/claims.yml" and (root / "results/heldout.lock").exists():
            return "the held-out run has happened: the claims are frozen"
        text = args.get("content") or args.get("new_string") or ""
        for e in args.get("edits") or []:
            text += "\n" + (e.get("new_string") or "")
        if SECRET.search(text):
            return "this edit contains what looks like a secret or a broker password"
        if rel.endswith(".py") and rel.startswith("src/") and PII_LOG.search(text):
            return "logs must not carry document text, names or dates of birth (AGENTS.md invariant 9)"
        if rel in DECISIONS and re.search(r"\.truth\b|r_true", text) and "def outcome" not in text:
            return "decision code must not read the simulation's truth (AGENTS.md invariant 4)"
        if (
            rel == "src/uo/renewal/pricing.py"
            and "enforce_enbp" in (args.get("old_string") or "")
            and "enforce_enbp" not in text
        ):
            return "the ENBP guard must stay the last step of every renewal price (AGENTS.md invariant 1)"
    if tool == "Bash":
        cmd = args.get("command", "")
        if re.search(r"\buo\s+heldout\b", cmd):
            return "the held-out study runs once, by a person, after the claims are committed and pushed"
        if re.search(r"\brm\b[^\n]*results/heldout", cmd):
            return "the held-out record must not be deleted"
        if re.search(r"(^|[;&|]\s*)(curl|wget)\s+(?!-s\s+localhost|localhost|-s\s+127\.0\.0\.1)", cmd):
            return "no network fetches from the shell; talk to the local service only"
    return None


def main() -> int:
    reason = check(json.load(sys.stdin))
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

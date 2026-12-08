import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "hooks"))

from guard import check  # noqa: E402


def write(path, text="x", old=None):
    args = {"file_path": str(path), "content": text}
    if old is not None:
        args = {"file_path": str(path), "old_string": old, "new_string": text}
    return {"tool_name": "Edit" if old is not None else "Write", "tool_input": args}


def test_generated_and_frozen(tmp_path):
    assert "generated" in check(write(tmp_path / "README.md"), tmp_path)
    assert "generated" in check(write(tmp_path / "docs/charts/a.svg"), tmp_path)
    assert "held-out" in check(write(tmp_path / "results/heldout.json"), tmp_path)
    assert check(write(tmp_path / "configs/claims.yml"), tmp_path) is None
    (tmp_path / "results").mkdir()
    (tmp_path / "results/heldout.lock").write_text("{}")
    assert "frozen" in check(write(tmp_path / "configs/claims.yml"), tmp_path)


def test_decision_code_rules(tmp_path):
    assert "truth" in check(write(tmp_path / "src/uo/validation/policy.py", "x = apps.truth['fronting']"), tmp_path)
    assert check(write(tmp_path / "src/uo/validation/outcomes.py", "x = apps.truth['fronting']"), tmp_path) is None
    old = "    p, capped_enbp = enforce_enbp(p, e)"
    assert "ENBP" in check(write(tmp_path / "src/uo/renewal/pricing.py", "    pass", old), tmp_path)
    assert "logs" in check(write(tmp_path / "src/uo/service/app.py", 'log.info("doc %s", d.text)'), tmp_path)
    assert "secret" in check(write(tmp_path / "a.env", "RABBITMQ_URL=amqps://prima:hunter2hunter@mq.example"), tmp_path)


def test_shell_rules():
    bash = lambda c: {"tool_name": "Bash", "tool_input": {"command": c}}  # noqa: E731
    assert check(bash("uv run uo heldout")) is not None
    assert check(bash("rm results/heldout.lock")) is not None
    assert check(bash("curl https://example.com")) is not None
    assert check(bash("curl -s localhost:8080/healthz")) is None
    assert check(bash("uv run uo dev")) is None

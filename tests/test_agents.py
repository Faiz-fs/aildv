"""Agent-integration regression checks (v0.5.0)."""

import json

from aildv.cli import main
from aildv.onboarding import AGENT_FILES, make_agent_documents


def put(root, relative, content=""):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_init_generates_handoff_template(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    assert main(["init", str(tmp_path)]) == 0
    handoff = (tmp_path / "ai" / "handoff.md").read_text(encoding="utf-8")
    assert "Handoff" in handoff
    assert "Verification evidence" in handoff


def test_agents_md_is_concise(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    assert main(["init", str(tmp_path)]) == 0
    lines = (tmp_path / "AGENTS.md").read_text(encoding="utf-8").splitlines()
    assert len(lines) < 150


def test_agent_pointer_files_are_opt_in(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    assert main(["init", str(tmp_path)]) == 0
    assert not (tmp_path / "CLAUDE.md").exists()


def test_agent_pointer_files_generated_when_requested(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    assert main(["init", str(tmp_path), "--agents", "claude,gemini,cursor"]) == 0
    for path in ("CLAUDE.md", "GEMINI.md", ".cursor/rules/aildv.mdc"):
        content = (tmp_path / path).read_text(encoding="utf-8")
        assert "AGENTS.md" in content
    assert (tmp_path / ".cursor/rules/aildv.mdc").read_text(encoding="utf-8").startswith("---")


def test_unknown_agent_is_ignored(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    assert main(["init", str(tmp_path), "--agents", "not-an-agent"]) == 0
    assert not (tmp_path / "not-an-agent").exists()


def test_agent_files_preserve_existing(tmp_path):
    put(tmp_path, "go.mod", "module example\n")
    put(tmp_path, "CLAUDE.md", "my own rules\n")
    assert main(["init", str(tmp_path), "--agents", "claude"]) == 0
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8") == "my own rules\n"


def test_make_agent_documents_covers_all_agents():
    documents = make_agent_documents(list(AGENT_FILES))
    assert set(documents) == set(AGENT_FILES.values())


def test_verify_output_writes_machine_readable_file(tmp_path, capsys):
    put(tmp_path, "go.mod", "module example\n")
    out = tmp_path / "results.json"
    assert main(["verify", str(tmp_path), "--json", "--output", str(out)]) == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["executed"] is False
    assert "steps" in payload
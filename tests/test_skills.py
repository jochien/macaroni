import os

from macaroni import skills


def test_ensure_agent_dir_writes_skills(monkeypatch, tmp_path):
    monkeypatch.setattr(skills, "AGENT_DIR", str(tmp_path / "agent"))
    path = skills.ensure_agent_dir()
    assert os.path.isdir(path)
    agents_md = os.path.join(path, "AGENTS.md")
    assert os.path.exists(agents_md)
    content = open(agents_md).read()
    # carries the key conventions a sub-agent needs
    assert "To-Dos" in content
    assert "roni messages" in content
    assert "short and plain-text" in content.lower() or "short" in content.lower()

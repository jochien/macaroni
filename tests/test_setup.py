import json

from macaroni import setup_doctor as S


def test_config_blocks():
    assert S.claude_block("/x/roni-mcp") == {
        "mcpServers": {"macaroni": {"command": "/x/roni-mcp"}}
    }
    assert S.vscode_block("/x/roni-mcp") == {
        "servers": {"macaroni": {"type": "stdio", "command": "/x/roni-mcp"}}
    }


def test_write_json_merge_creates_and_backs_up(tmp_path):
    path = tmp_path / "nested" / "config.json"
    ok, _ = S._write_json_merge(str(path), ["mcpServers", "macaroni"], {"command": "/x"})
    assert ok
    data = json.loads(path.read_text())
    assert data["mcpServers"]["macaroni"] == {"command": "/x"}

    # Merging again preserves siblings and writes a .bak
    (path.parent / "config.json")  # exists now
    data["other"] = {"keep": True}
    path.write_text(json.dumps(data))
    ok, _ = S._write_json_merge(str(path), ["mcpServers", "macaroni"], {"command": "/y"})
    assert ok
    merged = json.loads(path.read_text())
    assert merged["other"] == {"keep": True}
    assert merged["mcpServers"]["macaroni"] == {"command": "/y"}
    assert (tmp_path / "nested" / "config.json.bak").exists()


def test_write_json_merge_refuses_non_json(tmp_path):
    path = tmp_path / "commented.json"
    path.write_text("// a comment\n{\n}\n")
    ok, msg = S._write_json_merge(str(path), ["servers", "macaroni"], {"type": "stdio"})
    assert not ok
    assert "by hand" in msg


def test_server_command_returns_path():
    assert S.server_command().endswith("roni-mcp")

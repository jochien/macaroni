"""`roni setup` — the Macaroni install doctor.

Checks the things that actually trip people up, then prints the exact MCP config
for each AI client (optionally writing it with --write):

  1. Running on macOS
  2. Full Disk Access (can we read chat.db?)
  3. Automation -> Messages (can we drive the Messages app?)
  4. The absolute path to the `roni-mcp` server command
  5. A self-test (list the MCP tools)
  6. Per-client config blocks (Claude / OpenAI / VS Code)
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys

from . import messages as M

OK = "\u2705"
WARN = "\u26a0\ufe0f "
BAD = "\u274c"

CLAUDE_CONFIG = os.path.expanduser(
    "~/Library/Application Support/Claude/claude_desktop_config.json"
)
VSCODE_USER_MCP = os.path.expanduser(
    "~/Library/Application Support/Code/User/mcp.json"
)


# --------------------------------------------------------------------------- #
# Checks
# --------------------------------------------------------------------------- #
def server_command() -> str:
    """Absolute path to the installed `roni-mcp` console script."""
    candidate = os.path.join(os.path.dirname(sys.executable), "roni-mcp")
    if os.path.exists(candidate):
        return candidate
    return shutil.which("roni-mcp") or candidate


def check_macos() -> tuple[bool, str]:
    if platform.system() == "Darwin":
        return True, f"macOS {platform.mac_ver()[0]}"
    return False, f"{platform.system()} (Macaroni is macOS-only)"


def check_full_disk_access() -> tuple[bool, str]:
    try:
        con = M.connect()
        con.execute("SELECT COUNT(*) FROM message").fetchone()
        return True, "chat.db is readable"
    except FileNotFoundError as exc:
        return False, str(exc)
    except Exception as exc:  # PermissionError_ and sqlite errors
        return False, f"cannot read chat.db — grant Full Disk Access ({exc})"


def check_automation(probe: bool) -> tuple[bool | None, str]:
    """Best-effort check that Automation -> Messages is allowed.

    Returns True/False, or None if we skipped the probe. The probe uses a
    non-sending AppleScript; macOS may show a one-time permission dialog.
    """
    if not probe:
        return None, "skipped (use --probe to test; granted on first send)"
    if not shutil.which("osascript"):
        return None, "osascript not found"
    try:
        result = subprocess.run(
            ["osascript", "-e", 'tell application "Messages" to get name'],
            capture_output=True, text=True, timeout=15,
        )
    except subprocess.TimeoutExpired:
        return None, "a permission dialog may be open — click OK, then re-run"
    if result.returncode == 0:
        return True, "Messages automation is allowed"
    err = result.stderr.strip()
    if "-1743" in err or "Not authorized" in err:
        return False, "not authorized — allow under Privacy & Security -> Automation"
    return False, err or "automation probe failed"


def self_test() -> tuple[bool, str]:
    try:
        import importlib

        srv = importlib.import_module(f"{__package__}.mcp_server")
        tools = sorted(n for n in dir(srv) if n.startswith("messages_"))
        return True, "tools: " + ", ".join(tools)
    except SystemExit:
        return False, 'MCP not installed — run: pip install "macaroni[mcp]"'
    except Exception as exc:  # pragma: no cover - defensive
        return False, str(exc)


# --------------------------------------------------------------------------- #
# Client config
# --------------------------------------------------------------------------- #
def claude_block(cmd: str) -> dict:
    return {"mcpServers": {"macaroni": {"command": cmd}}}


def vscode_block(cmd: str) -> dict:
    return {"servers": {"macaroni": {"type": "stdio", "command": cmd}}}


def _write_json_merge(path: str, key_path: list[str], value: dict) -> tuple[bool, str]:
    """Safely merge ``value`` into the JSON file at ``path`` under ``key_path``.

    Backs up the original to ``<path>.bak``. Refuses to clobber a file it can't
    parse (e.g. one with comments) so hand-written config is never lost.
    """
    data: dict = {}
    if os.path.exists(path):
        try:
            with open(path) as fh:
                data = json.load(fh)
        except (ValueError, json.JSONDecodeError):
            return False, f"{path} exists but isn't plain JSON — edit it by hand"
        shutil.copy(path, path + ".bak")
    node = data
    for k in key_path[:-1]:
        node = node.setdefault(k, {})
    node[key_path[-1]] = value
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    return True, f"wrote {path}" + (" (backup at .bak)" if os.path.exists(path + ".bak") else "")


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def run(write: bool = False, probe: bool = False) -> int:
    cmd = server_command()
    print("\U0001F35D  Macaroni setup\n")

    overall_ok = True

    ok, detail = check_macos()
    print(f"{OK if ok else BAD} macOS: {detail}")
    overall_ok &= ok

    fda_ok, detail = check_full_disk_access()
    print(f"{OK if fda_ok else BAD} Full Disk Access: {detail}")
    overall_ok &= fda_ok

    auto_ok, detail = check_automation(probe)
    icon = OK if auto_ok else (WARN if auto_ok is None else BAD)
    print(f"{icon} Automation (Messages): {detail}")

    print(f"{OK if os.path.exists(cmd) else BAD} Server command: {cmd}")
    overall_ok &= os.path.exists(cmd)

    st_ok, detail = self_test()
    print(f"{OK if st_ok else WARN} Self-test: {detail}")

    # Client detection + config -------------------------------------------- #
    print("\n\u2014 Client configuration \u2014")

    claude_installed = os.path.isdir("/Applications/Claude.app") or os.path.isdir(
        os.path.dirname(CLAUDE_CONFIG)
    )
    vscode_installed = os.path.isdir("/Applications/Visual Studio Code.app") or bool(
        shutil.which("code")
    )
    chatgpt_installed = os.path.isdir("/Applications/ChatGPT.app")

    print(f"\nClaude Desktop {'(detected)' if claude_installed else '(not detected)'}")
    print(f"  config: {CLAUDE_CONFIG}")
    print("  " + json.dumps(claude_block(cmd)))

    print(f"\nVS Code {'(detected)' if vscode_installed else '(not detected)'}")
    print(f"  user config: {VSCODE_USER_MCP}  (or workspace .vscode/mcp.json)")
    print("  " + json.dumps(vscode_block(cmd)))

    print(f"\nChatGPT {'(detected)' if chatgpt_installed else '(not detected)'}")
    print("  Settings -> Connectors/MCP -> add a local server with command:")
    print(f"    {cmd}")

    if write:
        print("\n\u2014 Writing config \u2014")
        w_ok, msg = _write_json_merge(CLAUDE_CONFIG, ["mcpServers", "macaroni"],
                                      {"command": cmd})
        print(f"{OK if w_ok else WARN} Claude: {msg}")
        w_ok, msg = _write_json_merge(VSCODE_USER_MCP, ["servers", "macaroni"],
                                      {"type": "stdio", "command": cmd})
        print(f"{OK if w_ok else WARN} VS Code: {msg}")
        print("Restart the client(s) after writing.")

    print("\n\u2014 Next steps \u2014")
    if not fda_ok:
        print("  • Grant Full Disk Access to the app that launches the server "
              "(your terminal or the AI client), then restart it.")
    print("  • Grant the AI client Full Disk Access too (it spawns the server).")
    if not write:
        print("  • Re-run with --write to add the config automatically, or copy a "
              "block above.")
    print()

    return 0 if overall_ok else 1

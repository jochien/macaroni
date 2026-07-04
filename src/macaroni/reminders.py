"""Macaroni — Apple Reminders access.

All writes go through AppleScript (osascript); no direct database access.
The default list is "To-Dos" — the conventional Macaroni list.

Priority values follow the Reminders AppleScript dictionary:
  0 = none, 1 = high, 5 = medium, 9 = low.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, asdict

DEFAULT_LIST = "To-Dos"

# Priority constants (Reminders AppleScript)
PRIORITY_NONE = 0
PRIORITY_HIGH = 1
PRIORITY_MEDIUM = 5
PRIORITY_LOW = 9


@dataclass
class Reminder:
    name: str
    completed: bool = False
    priority: int = PRIORITY_NONE
    list_name: str = DEFAULT_LIST

    def as_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _as_literal(s: str) -> str:
    """Escape a Python string for use inside an AppleScript double-quoted literal."""
    return s.replace("\\", "\\\\").replace('"', '\\"')


def _run_osascript(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(["osascript", "-e", script], capture_output=True, text=True)


# --------------------------------------------------------------------------- #
# Read operations
# --------------------------------------------------------------------------- #
def list_reminders(list_name: str = DEFAULT_LIST) -> list[Reminder]:
    """Return all incomplete reminders from the given Reminders list."""
    script = f'''
tell application "Reminders"
  set theNames to name of (reminders of list "{_as_literal(list_name)}" whose completed is false)
  set text item delimiters to "\\n"
  set theText to theNames as text
  set text item delimiters to ""
  theText
end tell
'''
    result = _run_osascript(script)
    if result.returncode != 0:
        raise RuntimeError(f"reminders list failed: {result.stderr.strip()}")
    raw = result.stdout.strip()
    if not raw:
        return []
    names = [n for n in raw.split("\n") if n]
    return [Reminder(name=n, list_name=list_name) for n in names]


# --------------------------------------------------------------------------- #
# Write operations
# --------------------------------------------------------------------------- #
def add_reminder(
    name: str,
    list_name: str = DEFAULT_LIST,
    priority: int = PRIORITY_NONE,
) -> Reminder:
    """Add a new incomplete reminder to the given list.

    ``priority`` follows the Reminders AppleScript convention:
    0 = none, 1 = high, 5 = medium, 9 = low.
    """
    script = (
        f'tell application "Reminders" to make new reminder at end of '
        f'list "{_as_literal(list_name)}" with properties '
        f'{{name:"{_as_literal(name)}", priority:{priority}}}'
    )
    result = _run_osascript(script)
    if result.returncode != 0:
        raise RuntimeError(f"reminders add failed: {result.stderr.strip()}")
    return Reminder(name=name, priority=priority, list_name=list_name)


def complete_reminder(name: str, list_name: str = DEFAULT_LIST) -> Reminder:
    """Mark the first reminder matching ``name`` (exact) as completed."""
    script = (
        f'tell application "Reminders" to set completed of '
        f'(first reminder of list "{_as_literal(list_name)}" whose name is '
        f'"{_as_literal(name)}") to true'
    )
    result = _run_osascript(script)
    if result.returncode != 0:
        raise RuntimeError(f"reminders complete failed: {result.stderr.strip()}")
    return Reminder(name=name, completed=True, list_name=list_name)

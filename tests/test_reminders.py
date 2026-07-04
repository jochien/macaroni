"""Tests for the reminders module.

We cannot run osascript in CI, so every test monkeypatches
``reminders._run_osascript`` and verifies the AppleScript that would be
produced / the data returned.
"""
from __future__ import annotations

import subprocess
from unittest.mock import patch

import pytest

from macaroni import reminders as R


def _ok(stdout: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=[], returncode=0, stdout=stdout, stderr="")


def _err(stderr: str = "something went wrong") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr=stderr)


# --------------------------------------------------------------------------- #
# _as_literal
# --------------------------------------------------------------------------- #
def test_as_literal_quotes():
    assert R._as_literal('say "hi"') == 'say \\"hi\\"'


def test_as_literal_backslash():
    assert R._as_literal("back\\slash") == "back\\\\slash"


# --------------------------------------------------------------------------- #
# list_reminders
# --------------------------------------------------------------------------- #
def test_list_reminders_returns_items():
    with patch.object(R, "_run_osascript", return_value=_ok("Buy milk\nCall dentist")) as mock:
        items = R.list_reminders()
    assert len(items) == 2
    assert items[0].name == "Buy milk"
    assert items[1].name == "Call dentist"
    assert all(not i.completed for i in items)
    assert all(i.list_name == R.DEFAULT_LIST for i in items)
    # script should reference the list name
    script = mock.call_args[0][0]
    assert R.DEFAULT_LIST in script
    assert "completed is false" in script


def test_list_reminders_empty():
    with patch.object(R, "_run_osascript", return_value=_ok("")):
        items = R.list_reminders()
    assert items == []


def test_list_reminders_custom_list():
    with patch.object(R, "_run_osascript", return_value=_ok("Task A")) as mock:
        items = R.list_reminders("Work")
    assert items[0].list_name == "Work"
    assert "Work" in mock.call_args[0][0]


def test_list_reminders_name_with_comma():
    """Reminder names containing ', ' must not be split incorrectly."""
    with patch.object(R, "_run_osascript", return_value=_ok("Buy milk, eggs, bread")):
        items = R.list_reminders()
    assert len(items) == 1
    assert items[0].name == "Buy milk, eggs, bread"


def test_list_reminders_error_raises():
    with patch.object(R, "_run_osascript", return_value=_err("list not found")):
        with pytest.raises(RuntimeError, match="reminders list failed"):
            R.list_reminders()


# --------------------------------------------------------------------------- #
# add_reminder
# --------------------------------------------------------------------------- #
def test_add_reminder_returns_reminder():
    with patch.object(R, "_run_osascript", return_value=_ok()) as mock:
        reminder = R.add_reminder("Pick up coffee")
    assert reminder.name == "Pick up coffee"
    assert not reminder.completed
    assert reminder.priority == R.PRIORITY_NONE
    assert reminder.list_name == R.DEFAULT_LIST
    script = mock.call_args[0][0]
    assert "Pick up coffee" in script
    assert R.DEFAULT_LIST in script


def test_add_reminder_with_priority():
    with patch.object(R, "_run_osascript", return_value=_ok()) as mock:
        reminder = R.add_reminder("Urgent thing", priority=R.PRIORITY_HIGH)
    assert reminder.priority == R.PRIORITY_HIGH
    assert str(R.PRIORITY_HIGH) in mock.call_args[0][0]


def test_add_reminder_escapes_special_chars():
    with patch.object(R, "_run_osascript", return_value=_ok()) as mock:
        R.add_reminder('Say "hello"')
    assert '\\"hello\\"' in mock.call_args[0][0]


def test_add_reminder_error_raises():
    with patch.object(R, "_run_osascript", return_value=_err("list not found")):
        with pytest.raises(RuntimeError, match="reminders add failed"):
            R.add_reminder("Something")


# --------------------------------------------------------------------------- #
# complete_reminder
# --------------------------------------------------------------------------- #
def test_complete_reminder_returns_reminder():
    with patch.object(R, "_run_osascript", return_value=_ok()) as mock:
        reminder = R.complete_reminder("Buy milk")
    assert reminder.name == "Buy milk"
    assert reminder.completed
    assert reminder.list_name == R.DEFAULT_LIST
    script = mock.call_args[0][0]
    assert "Buy milk" in script
    assert "completed" in script
    assert "true" in script


def test_complete_reminder_custom_list():
    with patch.object(R, "_run_osascript", return_value=_ok()) as mock:
        R.complete_reminder("Task A", list_name="Work")
    assert "Work" in mock.call_args[0][0]


def test_complete_reminder_error_raises():
    with patch.object(R, "_run_osascript", return_value=_err("no reminder")):
        with pytest.raises(RuntimeError, match="reminders complete failed"):
            R.complete_reminder("Non-existent")


# --------------------------------------------------------------------------- #
# Reminder.as_dict
# --------------------------------------------------------------------------- #
def test_reminder_as_dict():
    r = R.Reminder(name="Test", completed=False, priority=R.PRIORITY_HIGH, list_name="Work")
    d = r.as_dict()
    assert d == {
        "name": "Test",
        "completed": False,
        "priority": R.PRIORITY_HIGH,
        "list_name": "Work",
    }

import os

import pytest

from macaroni import lock as L


def test_single_instance_blocks_second(monkeypatch, tmp_path):
    monkeypatch.setattr(L, "HOME", str(tmp_path))
    with L.single_instance("listen"):
        assert L.is_running("listen") == os.getpid()
        with pytest.raises(L.AlreadyRunning):
            with L.single_instance("listen"):
                pass
    # released on exit
    assert L.is_running("listen") is None


def test_stale_lock_is_reclaimed(monkeypatch, tmp_path):
    monkeypatch.setattr(L, "HOME", str(tmp_path))
    # Write a lock for a PID that cannot be alive.
    os.makedirs(str(tmp_path), exist_ok=True)
    with open(L.lock_path("listen"), "w") as fh:
        fh.write("999999")
    assert L.is_running("listen") is None  # stale -> not running
    with L.single_instance("listen"):  # should reclaim, not raise
        assert L.is_running("listen") == os.getpid()

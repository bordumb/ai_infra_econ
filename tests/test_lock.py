"""Tests for the concurrent-run lock."""

from __future__ import annotations

import pytest

from ccaudit.lock import with_lock


def test_lock_acquires_and_releases(tmp_path) -> None:
    with with_lock(tmp_path):
        assert (tmp_path / ".lock").exists()
    assert not (tmp_path / ".lock").exists()


def test_concurrent_lock_raises(tmp_path) -> None:
    with with_lock(tmp_path):
        with pytest.raises(RuntimeError, match="another ccaudit run"):
            with with_lock(tmp_path):
                pass

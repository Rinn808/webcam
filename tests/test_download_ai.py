"""Tải model AI: chỉ trên máy chạy được. Không tải thật."""

import runpy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("engine", "times", "code"),
    [("mlx", 1, 0), ("faster", 0, 1)],
)
def test_only_downloads_a_model_that_can_run(
    monkeypatch, config, engine, times, code
) -> None:
    script = runpy.run_path(str(ROOT / "scripts" / "download_ai_model.py"))
    fetch = Mock()
    names = script["main"].__globals__
    monkeypatch.setitem(names, "snapshot_download", fetch)
    monkeypatch.setitem(names, "load_settings", lambda: config)
    services = SimpleNamespace(engines=(engine,))
    monkeypatch.setitem(names, "get_platform_services", lambda _: services)
    assert script["main"]() == code
    assert fetch.call_count == times
    if times:
        assert fetch.call_args.kwargs["revision"] == config.ai.local_revision

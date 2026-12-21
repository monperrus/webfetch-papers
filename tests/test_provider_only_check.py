"""provider_only_check.py sends the OpenAlex API key, and says so when it has none."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import provider_only_check as poc


def fake_keyring(monkeypatch: pytest.MonkeyPatch, value: str | None) -> None:
    mod = types.ModuleType("keyring")
    mod.get_password = lambda service, name: value  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "keyring", mod)
    poc.api_key.cache_clear()


def test_missing_key_warns(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    fake_keyring(monkeypatch, None)
    assert poc.api_key() is None
    assert "no OpenAlex API key" in capsys.readouterr().err


def test_missing_keyring_module_warns(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setitem(sys.modules, "keyring", None)  # import keyring raises ImportError
    poc.api_key.cache_clear()
    assert poc.api_key() is None
    assert "no OpenAlex API key" in capsys.readouterr().err


def test_key_is_appended_to_openalex_requests_only(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_keyring(monkeypatch, "K123")
    seen = []

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"{}"

    def urlopen(req, timeout):
        seen.append(req.full_url)
        return Resp()

    monkeypatch.setattr(poc.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(poc.time, "sleep", lambda s: None)
    monkeypatch.setattr(poc.json, "load", lambda r: {})
    poc.get_json(f"{poc.OPENALEX}/works?filter=x")
    poc.get_json(f"{poc.OPENALEX}/sources")
    assert seen == [f"{poc.OPENALEX}/works?filter=x&api_key=K123", f"{poc.OPENALEX}/sources?api_key=K123"]
    poc.api_key.cache_clear()

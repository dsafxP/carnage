"""Tests for eix failure handling."""

from __future__ import annotations

from subprocess import CompletedProcess

import pytest

import carnage.core.eix.eix as eix_module
import carnage.core.eix.search as search_module
import carnage.core.eix.use as use_module


def _fake_result(stdout: str, returncode: int = 0) -> CompletedProcess[bytes]:
    return CompletedProcess(["eix"], returncode, stdout.encode(), b"")


def _fake_text_result(stdout: str, returncode: int = 0) -> CompletedProcess[str]:
    return CompletedProcess(["eix"], returncode, stdout, "")


@pytest.fixture(autouse=True)
def no_remote_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(use_module, "has_remote_cache", lambda: False)


def _patch_runner(monkeypatch: pytest.MonkeyPatch, calls: list[list[str]], stdout: str) -> None:
    def fake_tracked_run(cmd: list[str], *args, **kwargs) -> CompletedProcess[bytes]:
        calls.append(cmd)
        return _fake_result(stdout)

    monkeypatch.setattr(eix_module, "tracked_run", fake_tracked_run)


def test_local_hit_never_consults_remote(monkeypatch: pytest.MonkeyPatch) -> None:
    xml = '<eix><category name="app-editors"><package name="vim"/></category></eix>'
    calls: list[list[str]] = []
    _patch_runner(monkeypatch, calls, xml)

    assert eix_module.run_xml_query(["vim"]) == xml.encode()
    assert calls == [["eix", "--xml", "vim"]]


def test_local_miss_falls_back_to_remote(monkeypatch: pytest.MonkeyPatch) -> None:
    xml = '<eix><category name="app-editors"><package name="vim"/></category></eix>'
    calls: list[list[str]] = []
    results = [_fake_result("", 1), _fake_result(xml)]

    def fake_tracked_run(cmd: list[str], *args, **kwargs) -> CompletedProcess[bytes]:
        calls.append(cmd)
        return results.pop(0)

    monkeypatch.setattr(eix_module, "tracked_run", fake_tracked_run)

    assert eix_module.run_xml_query(["vim"]) == xml.encode()
    assert calls == [["eix", "--xml", "vim"], ["eix", "-R", "--xml", "vim"]]


def test_broken_local_output_falls_back_to_remote(monkeypatch: pytest.MonkeyPatch) -> None:
    xml = '<eix><category name="app-editors"><package name="vim"/></category></eix>'
    results = [_fake_result("eix: error: broken cache", 2), _fake_result(xml)]

    def fake_tracked_run(cmd: list[str], *args, **kwargs) -> CompletedProcess[bytes]:
        return results.pop(0)

    monkeypatch.setattr(eix_module, "tracked_run", fake_tracked_run)

    assert eix_module.run_xml_query(["vim"]) == xml.encode()


def test_double_miss_returns_none(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    _patch_runner(monkeypatch, calls, "")

    assert eix_module.run_xml_query(["vim"]) is None
    assert [cmd[:3] for cmd in calls] == [["eix", "--xml", "vim"], ["eix", "-R", "--xml"]]


def test_no_matches_is_not_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    # eix exits 1 when nothing matches and prints nothing at all.
    monkeypatch.setattr(eix_module, "tracked_run", lambda *a, **k: _fake_result("", 1))

    assert search_module.fetch_packages_by_query(["vim"], append_cfg=False) == []


def test_non_xml_output_is_not_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(eix_module, "tracked_run", lambda *a, **k: _fake_result("eix: error: broken cache"))

    assert search_module.fetch_packages_by_query(["vim"], append_cfg=False) == []


def test_valid_xml_is_still_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    xml = '<eix><category name="app-editors"><package name="vim"/></category></eix>'
    monkeypatch.setattr(eix_module, "tracked_run", lambda *a, **k: _fake_result(xml))

    packages = search_module.fetch_packages_by_query(["vim"], append_cfg=False)

    assert [package.full_name for package in packages] == ["app-editors/vim"]


def test_use_flag_listing_checks_the_exit_status(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}

    def fake_tracked_run(*args, **kwargs):
        seen.update(kwargs)
        return _fake_text_result("flag-a\nflag-b\n")

    monkeypatch.setattr(use_module, "tracked_run", fake_tracked_run)

    assert use_module.get_all_useflags() == ["flag-a", "flag-b"]
    assert seen.get("check") is True

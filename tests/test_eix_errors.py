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


def test_both_databases_are_consulted(monkeypatch: pytest.MonkeyPatch) -> None:
    xml = '<eix><category name="app-editors"><package name="vim"/></category></eix>'
    calls: list[list[str]] = []
    _patch_runner(monkeypatch, calls, xml)

    assert eix_module.run_xml_query_union(["vim"]) == (xml.encode(), xml.encode())
    assert calls == [["eix", "--xml", "vim"], ["eix", "-R", "--xml", "vim"]]


def test_local_miss_still_returns_remote(monkeypatch: pytest.MonkeyPatch) -> None:
    xml = '<eix><category name="app-editors"><package name="vim"/></category></eix>'
    calls: list[list[str]] = []
    results = [_fake_result("", 1), _fake_result(xml)]

    def fake_tracked_run(cmd: list[str], *args, **kwargs) -> CompletedProcess[bytes]:
        calls.append(cmd)
        return results.pop(0)

    monkeypatch.setattr(eix_module, "tracked_run", fake_tracked_run)

    assert eix_module.run_xml_query_union(["vim"]) == (None, xml.encode())
    assert calls == [["eix", "--xml", "vim"], ["eix", "-R", "--xml", "vim"]]


def test_broken_local_output_keeps_remote(monkeypatch: pytest.MonkeyPatch) -> None:
    xml = '<eix><category name="app-editors"><package name="vim"/></category></eix>'
    results = [_fake_result("eix: error: broken cache", 2), _fake_result(xml)]

    def fake_tracked_run(cmd: list[str], *args, **kwargs) -> CompletedProcess[bytes]:
        return results.pop(0)

    monkeypatch.setattr(eix_module, "tracked_run", fake_tracked_run)

    assert eix_module.run_xml_query_union(["vim"]) == (None, xml.encode())


def test_double_miss_returns_none_pair(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    _patch_runner(monkeypatch, calls, "")

    assert eix_module.run_xml_query_union(["vim"]) == (None, None)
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


LOCAL_XML = """<eix>
  <category name="app-editors">
    <package name="vim">
      <description>Local description</description>
      <version id="9.0.0" EAPI="8" repository="gentoo" virtual="0"/>
    </package>
  </category>
</eix>
"""

REMOTE_XML = """<eix>
  <category name="app-editors">
    <package name="vim">
      <description>Stale remote description</description>
      <version id="9.0.0" EAPI="8" repository="guru" virtual="0"/>
      <version id="9.1.0" EAPI="8" repository="guru" virtual="0"/>
    </package>
    <package name="ghost">
      <description>Remote-only package</description>
      <version id="1.0" EAPI="8" repository="pypi" virtual="0"/>
    </package>
  </category>
</eix>
"""


def _union(monkeypatch: pytest.MonkeyPatch, local: str, remote: str) -> list:
    results = [_fake_result(local), _fake_result(remote)]
    monkeypatch.setattr(eix_module, "tracked_run", lambda *a, **k: results.pop(0))
    return search_module.fetch_packages_by_query(["vim"], append_cfg=False)


def test_union_keeps_remote_only_packages(monkeypatch: pytest.MonkeyPatch) -> None:
    packages = _union(monkeypatch, LOCAL_XML, REMOTE_XML)

    assert sorted(p.full_name for p in packages) == ["app-editors/ghost", "app-editors/vim"]


def test_union_prefers_local_rows_on_conflict(monkeypatch: pytest.MonkeyPatch) -> None:
    (vim,) = [p for p in _union(monkeypatch, LOCAL_XML, REMOTE_XML) if p.name == "vim"]

    # The local (9.0.0, gentoo) row survives alongside remote's (9.0.0,
    # guru): same id in two repos is two versions, not a conflict.
    # Description comes from the local package.
    assert vim.description == "Local description"
    by_key = {(v.id, v.repository) for v in vim.versions}
    assert by_key == {("9.0.0", "gentoo"), ("9.0.0", "guru"), ("9.1.0", "guru")}


def test_union_of_two_misses_is_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(eix_module, "tracked_run", lambda *a, **k: _fake_result("", 1))

    assert search_module.fetch_packages_by_query(["vim"], append_cfg=False) == []

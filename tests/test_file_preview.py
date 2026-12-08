"""Tests for installed-file previews in the operation log."""

from __future__ import annotations

from pathlib import Path

import pytest
from rich.syntax import Syntax
from textual.app import App, ComposeResult

import carnage.tui.widgets.browse.package_detail as detail_module
from carnage.core.eix.search import Package, PackageVersion
from carnage.tui.widgets.browse.package_detail import (
    _PREVIEW_MAX_BYTES,
    _PREVIEW_MAX_LINES,
    PackageDetailWidget,
    _build_file_tree,
)


def _version() -> PackageVersion:
    return PackageVersion(
        id="1.0",
        eapi="8",
        repository="gentoo",
        virtual=False,
        installed=True,
        install_date=None,
        install_eapi=None,
        src_uri=None,
        iuse=[],
        iuse_default=[],
        required_use=None,
        depend=None,
        rdepend=None,
        bdepend=None,
        pdepend=None,
        idepend=None,
        masks=[],
        unmasks=[],
        properties=[],
        restricts=[],
        use_enabled=[],
        use_disabled=[],
    )


def _package() -> Package:
    return Package(
        category="app-editors",
        name="vim",
        description="d",
        homepage=None,
        licenses=[],
        versions=[_version()],
    )


class _Harness(App[None]):
    blocked = False

    def __init__(self, package: Package) -> None:
        super().__init__()
        self._package = package

    def compose(self) -> ComposeResult:
        yield PackageDetailWidget(self._package)


class _Config:
    expand = False
    syntax_style = "monokai"


class _FakeNode:
    """Records add()/add_leaf() calls with their data payloads."""

    def __init__(self) -> None:
        self.branches: list[tuple[str, object, _FakeNode]] = []
        self.leaves: list[tuple[str, object]] = []

    def add(self, label, data=None, expand: bool = False) -> _FakeNode:
        child = _FakeNode()
        self.branches.append((str(label), data, child))
        return child

    def add_leaf(self, label, data=None) -> None:
        self.leaves.append((str(label), data))


def _node_data(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(detail_module, "get_config", lambda: _Config())
    contents = {
        "/etc/vimrc": ["obj", "x", "y"],
        "/usr/bin/vim": ["obj", "x", "y"],
        "/usr/bin/link": ["sym", "x", "y"],
        "/var/empty": ["dir", "x", "y"],
    }

    root = _FakeNode()
    _build_file_tree(root, "", contents)  # type: ignore[arg-type]

    found: dict[str, object] = {}

    def walk(node: _FakeNode) -> None:
        for _label, data, child in node.branches:
            if isinstance(data, tuple):
                found[data[0]] = data
            walk(child)
        for _label, data in node.leaves:
            if isinstance(data, tuple):
                found[data[0]] = data

    walk(root)
    return found


def test_tree_nodes_carry_path_and_type(monkeypatch: pytest.MonkeyPatch) -> None:
    found = _node_data(monkeypatch)

    assert found["/etc/vimrc"] == ("/etc/vimrc", "obj")
    assert found["/usr/bin/vim"] == ("/usr/bin/vim", "obj")
    assert found["/usr/bin/link"] == ("/usr/bin/link", "sym")
    assert found["/var/empty"] == ("/var/empty", "dir")


def _select(widget: PackageDetailWidget, path: str, entry_type: str | None) -> None:
    from unittest.mock import Mock

    tree = Mock()
    tree.id = "pkg-files-tree"
    node = Mock()
    node.tree = tree
    node.data = (path, entry_type)
    widget.on_tree_node_selected(Mock(node=node))


async def test_dirs_symlinks_and_bare_nodes_are_ignored() -> None:
    app = _Harness(_package())

    async with app.run_test() as pilot:
        widget = app.query_one(PackageDetailWidget)
        await pilot.pause(0.5)

        calls: list[str] = []
        widget._preview_file = lambda path: calls.append(path)  # type: ignore[method-assign]

        _select(widget, "/var/empty", "dir")
        _select(widget, "/usr/bin/link", "sym")
        _select(widget, "", "obj")

        assert calls == []


async def test_other_trees_are_ignored() -> None:
    app = _Harness(_package())

    async with app.run_test() as pilot:
        widget = app.query_one(PackageDetailWidget)
        await pilot.pause(0.5)

        from unittest.mock import Mock

        calls: list[str] = []
        widget._preview_file = lambda path: calls.append(path)  # type: ignore[method-assign]

        tree = Mock()
        tree.id = "pkg-deps-tree"
        node = Mock()
        node.tree = tree
        node.data = ("/etc/vimrc", "obj")
        widget.on_tree_node_selected(Mock(node=node))

        assert calls == []


async def test_text_file_preview_reaches_the_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(detail_module, "get_config", lambda: _Config())

    target = tmp_path / "vimrc"
    target.write_text('set number\nsyntax on\n" comment\n')

    app = _Harness(_package())

    async with app.run_test() as pilot:
        widget = app.query_one(PackageDetailWidget)
        await pilot.pause(0.5)

        shown: list[tuple[str, object]] = []
        monkeypatch.setattr(
            widget.app.screen, "log_preview", lambda header, body: shown.append((header, body)), raising=False
        )

        widget._preview_file(str(target))
        await pilot.pause(1.5)

        assert len(shown) == 1
        header, body = shown[0]
        assert str(target) in header
        assert isinstance(body, Syntax)
        assert "syntax on" in body.code


async def test_binary_file_is_not_previewed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(detail_module, "get_config", lambda: _Config())

    target = tmp_path / "binary"
    target.write_bytes(b"\x7fELF\x02\x01\x00\x00" + b"\x00" * 100)

    app = _Harness(_package())

    async with app.run_test() as pilot:
        widget = app.query_one(PackageDetailWidget)
        await pilot.pause(0.5)

        shown: list[tuple[str, object]] = []
        monkeypatch.setattr(
            widget.app.screen, "log_preview", lambda header, body: shown.append((header, body)), raising=False
        )

        widget._preview_file(str(target))
        await pilot.pause(1.5)

        assert len(shown) == 1
        assert "binary" in str(shown[0][1])


async def test_huge_text_file_is_truncated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(detail_module, "get_config", lambda: _Config())
    monkeypatch.setattr(detail_module, "_PREVIEW_MAX_BYTES", 100)
    monkeypatch.setattr(detail_module, "_PREVIEW_MAX_LINES", 3)

    target = tmp_path / "huge.log"
    target.write_text("\n".join(f"line {i}" for i in range(50)) + "\n")

    app = _Harness(_package())

    async with app.run_test() as pilot:
        widget = app.query_one(PackageDetailWidget)
        await pilot.pause(0.5)

        shown: list[tuple[str, object]] = []
        monkeypatch.setattr(
            widget.app.screen, "log_preview", lambda header, body: shown.append((header, body)), raising=False
        )

        widget._preview_file(str(target))
        await pilot.pause(1.5)

        assert len(shown) == 1
        body = shown[0][1]
        assert isinstance(body, Syntax)
        assert "truncated" in body.code
        assert "line 49" not in body.code


async def test_missing_file_notifies(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(detail_module, "get_config", lambda: _Config())

    app = _Harness(_package())

    async with app.run_test() as pilot:
        widget = app.query_one(PackageDetailWidget)
        await pilot.pause(0.5)

        notes: list[str] = []
        monkeypatch.setattr(widget, "notify", lambda message, **kwargs: notes.append(str(message)))

        widget._preview_file(str(tmp_path / "gone"))
        await pilot.pause(1.5)

        assert any("gone" in note for note in notes)


def test_preview_cap_documented_in_code() -> None:
    assert _PREVIEW_MAX_BYTES == 1_000_000
    assert _PREVIEW_MAX_LINES == 20_000


async def test_empty_file_shows_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from rich.text import Text

    monkeypatch.setattr(detail_module, "get_config", lambda: _Config())

    target = tmp_path / "empty"
    target.write_text("")

    app = _Harness(_package())

    async with app.run_test() as pilot:
        widget = app.query_one(PackageDetailWidget)
        await pilot.pause(0.5)

        shown: list[tuple[str, object]] = []
        monkeypatch.setattr(
            widget.app.screen, "log_preview", lambda header, body: shown.append((header, body)), raising=False
        )

        widget._preview_file(str(target))
        await pilot.pause(1.5)

        assert len(shown) == 1
        assert isinstance(shown[0][1], Text)
        assert "empty" in str(shown[0][1]).lower()

"""Tests for the ebuild tab availability gating."""

from __future__ import annotations

import pytest
from rich.console import Group
from textual.app import App, ComposeResult
from textual.widgets import Static, TabPane

import carnage.tui.widgets.browse.package_detail as detail_module
from carnage.core.eix.search import Package, PackageVersion
from carnage.tui.widgets.browse.package_detail import PackageDetailWidget


def _version(version_id: str, repository: str | None) -> PackageVersion:
    return PackageVersion(
        id=version_id,
        eapi="8",
        repository=repository,
        virtual=False,
        installed=False,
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
        versions=[
            _version("9.0.0", "gentoo"),
            _version("9.0.0", "guru"),
        ],
    )


class _Harness(App[None]):
    blocked = False

    def __init__(self, package: Package) -> None:
        super().__init__()
        self._package = package

    def compose(self) -> ComposeResult:
        yield PackageDetailWidget(self._package)


def _tab_ids(widget: PackageDetailWidget) -> list[str | None]:
    return [pane.id for pane in widget.query(TabPane)]


async def test_ebuild_tab_sits_before_installed_files() -> None:
    app = _Harness(_package())

    async with app.run_test() as pilot:
        widget = app.query_one(PackageDetailWidget)
        await pilot.pause(0.5)

        ids = _tab_ids(widget)
        assert ids.index("tab-ebuild") < ids.index("tab-files")


async def test_ebuild_tab_starts_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(detail_module, "find_ebuild", lambda cpv, repo: None)

    app = _Harness(_package())

    async with app.run_test() as pilot:
        widget = app.query_one(PackageDetailWidget)
        await pilot.pause(1.5)

        assert widget.query_one("#tab-ebuild", TabPane).disabled is True


async def test_available_ebuild_enables_the_tab(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    ebuild = tmp_path / "vim-9.0.0.ebuild"
    ebuild.write_text('DESCRIPTION="vim"\n')
    monkeypatch.setattr(detail_module, "find_ebuild", lambda cpv, repo: str(ebuild))

    app = _Harness(_package())

    async with app.run_test() as pilot:
        widget = app.query_one(PackageDetailWidget)
        await pilot.pause(1.5)

        assert widget.query_one("#tab-ebuild", TabPane).disabled is False
        content = widget.query_one("#pkg-ebuild-content", Static).content
        assert isinstance(content, Group)
        assert "vim-9.0.0.ebuild" in str(content.renderables[0])


async def test_missing_ebuild_disables_the_tab(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(detail_module, "find_ebuild", lambda cpv, repo: None)

    app = _Harness(_package())

    async with app.run_test() as pilot:
        widget = app.query_one(PackageDetailWidget)
        await pilot.pause(1.5)

        assert widget.query_one("#tab-ebuild", TabPane).disabled is True


async def test_selecting_across_the_boundary_flips_the_tab(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    ebuild = tmp_path / "vim-9.0.0.ebuild"
    ebuild.write_text('DESCRIPTION="vim"\n')
    calls: list[tuple[str, str | None]] = []

    def fake_find(cpv: str, repo: str | None) -> str | None:
        calls.append((cpv, repo))
        return str(ebuild) if repo == "gentoo" else None

    monkeypatch.setattr(detail_module, "find_ebuild", fake_find)

    app = _Harness(_package())

    async with app.run_test() as pilot:
        from textual.widgets import DataTable

        widget = app.query_one(PackageDetailWidget)
        await pilot.pause(1.5)

        # Default selection is the last version: (9.0.0, guru), no ebuild.
        assert widget.query_one("#tab-ebuild", TabPane).disabled is True

        table = widget.query_one("#pkg-versions-table", DataTable)
        guru_key = table._row_locations.get_key(1)
        gentoo_key = table._row_locations.get_key(0)
        assert guru_key is not None and gentoo_key is not None

        widget.on_data_table_row_selected(DataTable.RowSelected(data_table=table, cursor_row=0, row_key=gentoo_key))
        await pilot.pause(1.5)

        assert widget.query_one("#tab-ebuild", TabPane).disabled is False

        widget.on_data_table_row_selected(DataTable.RowSelected(data_table=table, cursor_row=1, row_key=guru_key))
        await pilot.pause(1.5)

        assert widget.query_one("#tab-ebuild", TabPane).disabled is True

        # State and content share one findname2 per selection: mount plus
        # two selection changes, no separate availability query.
        assert len(calls) == 3


async def test_mark_installed_enables_ebuild_tab(monkeypatch: pytest.MonkeyPatch) -> None:
    from carnage.tui.widgets.browse.browse_tab import BrowseTab

    class _BrowseHarness(App[None]):
        blocked = False

        def compose(self) -> ComposeResult:
            yield BrowseTab()

    monkeypatch.setattr(BrowseTab, "_remove_detail_widget", lambda self: None)

    async with _BrowseHarness().run_test() as pilot:
        await pilot.pause(0.5)
        browse_tab = pilot.app.query_one(BrowseTab)
        widget = PackageDetailWidget(_package())
        await browse_tab.query_one("#browse-detail").mount(widget)
        await pilot.pause(0.5)

        widget.query_one("#tab-ebuild", TabPane).disabled = True
        widget.query_one("#tab-files").disabled = True

        widget._mark_installed("9.0.0", "gentoo", "app-editors/vim")

        assert widget.query_one("#tab-ebuild", TabPane).disabled is False
        assert widget.query_one("#tab-files").disabled is False


async def test_mark_uninstalled_disables_ebuild_tab(monkeypatch: pytest.MonkeyPatch) -> None:
    from carnage.tui.widgets.browse.browse_tab import BrowseTab

    class _BrowseHarness(App[None]):
        blocked = False

        def compose(self) -> ComposeResult:
            yield BrowseTab()

    monkeypatch.setattr(BrowseTab, "_remove_detail_widget", lambda self: None)

    async with _BrowseHarness().run_test() as pilot:
        await pilot.pause(0.5)
        browse_tab = pilot.app.query_one(BrowseTab)
        widget = PackageDetailWidget(_package())
        await browse_tab.query_one("#browse-detail").mount(widget)
        await pilot.pause(0.5)

        widget._mark_uninstalled("app-editors/vim")

        assert widget.query_one("#tab-ebuild", TabPane).disabled is True
        assert widget.query_one("#tab-files").disabled is True

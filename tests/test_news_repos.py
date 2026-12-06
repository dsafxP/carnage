"""Tests for multi-repo news loading."""

from __future__ import annotations

from pathlib import Path

import pytest

import carnage.core.portage.news as news_module
from carnage.core.portage.news import News, get_news


def _repo(root: Path, name: str) -> Path:
    news_dir = root / name / "metadata" / "news"
    news_dir.mkdir(parents=True)
    return news_dir


def _item(news_dir: Path, item_name: str, title: str) -> None:
    item_dir = news_dir / item_name
    item_dir.mkdir()
    (item_dir / f"{item_name}.en.txt").write_text(
        f"Title: {title}\nAuthor: Tester\nPosted: {item_name[:10]}\nNews-Item-Format: 2.0\n\nBody text.\n"
    )


def _tracking(tracking_dir: Path, repo: str, unread: list[str], read: list[str]) -> Path:
    tracking_dir.mkdir(parents=True, exist_ok=True)
    (tracking_dir / f"news-{repo}.unread").write_text("\n".join(unread) + "\n")
    (tracking_dir / f"news-{repo}.read").write_text("\n".join(read) + "\n")
    return tracking_dir


class _Repo:
    def __init__(self, name: str, location: str) -> None:
        self.name = name
        self.location = location


@pytest.fixture
def two_repos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    repos_root = tmp_path / "repos"
    gentoo_dir = _repo(repos_root, "gentoo")
    stuff_dir = _repo(repos_root, "stuff")

    _item(gentoo_dir, "2024-01-15-gentoo-thing", "Gentoo thing")
    _item(stuff_dir, "2026-05-06-stuff-thing", "Stuff thing")
    _item(stuff_dir, "2026-05-07-stuff-second", "Stuff second")

    _tracking(
        tmp_path / "news",
        "gentoo",
        unread=["2024-01-15-gentoo-thing"],
        read=[],
    )
    _tracking(
        tmp_path / "news",
        "stuff",
        unread=["2026-05-06-stuff-thing", "2026-05-07-stuff-second"],
        read=[],
    )

    settings = type("Settings", (), {"repositories": [_Repo("gentoo", str(repos_root / "gentoo"))]})()
    object.__setattr__(settings, "__getitem__", lambda self, key: {"EROOT": str(tmp_path)}[key])

    real_ctx = news_module.ctx

    class _FakeCtx:
        settings: object
        vardbapi: object

    fake = _FakeCtx()
    fake.settings = settings
    fake.vardbapi = real_ctx.vardbapi
    monkeypatch.setattr(news_module, "ctx", fake)
    monkeypatch.setattr(news_module, "_news_repos", lambda: [("gentoo", gentoo_dir), ("stuff", stuff_dir)])
    monkeypatch.setattr(news_module, "_news_tracking_dir", lambda: tmp_path / "news")
    monkeypatch.setattr(news_module, "_profile_path", lambda: None)

    from portage.news import NewsItem

    monkeypatch.setattr(NewsItem, "isRelevant", lambda self, *args: True)

    return gentoo_dir, stuff_dir


def test_items_carry_their_repo(two_repos: tuple[Path, Path]) -> None:
    items = get_news()

    by_name = {item.name: item for item in items}
    assert by_name["2024-01-15-gentoo-thing"].repo == "gentoo"
    assert by_name["2026-05-06-stuff-thing"].repo == "stuff"
    assert all(isinstance(item, News) for item in items)


def test_unread_come_first_regardless_of_repo(two_repos: tuple[Path, Path]) -> None:
    items = get_news()

    assert all(not item.read for item in items)

    dates = [item.date for item in items]
    assert dates == sorted(dates)


def test_read_items_sort_after_unread(two_repos: tuple[Path, Path], tmp_path: Path) -> None:
    """A read item from one repo sorts after unread items from another."""
    tracking_dir = tmp_path / "news"
    (tracking_dir / "news-stuff.unread").write_text("2026-05-06-stuff-thing\n")
    (tracking_dir / "news-stuff.read").write_text("2026-05-07-stuff-second\n")

    items = get_news()

    assert [(item.name, item.read) for item in items] == [
        ("2024-01-15-gentoo-thing", False),
        ("2026-05-06-stuff-thing", False),
        ("2026-05-07-stuff-second", True),
    ]


def test_only_tracked_items_appear(tmp_path: Path, two_repos: tuple[Path, Path]) -> None:
    gentoo_dir, _ = two_repos
    _item(gentoo_dir, "2030-01-01-untracked", "Nobody tracks me")

    assert "2030-01-01-untracked" not in {item.name for item in get_news()}


def test_empty_tracking_yields_no_items(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(news_module, "_news_repos", lambda: [("gentoo", tmp_path)])
    monkeypatch.setattr(news_module, "_news_tracking_dir", lambda: tmp_path / "missing")

    assert get_news() == []

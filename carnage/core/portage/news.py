"""Utilities for managing repository news (GLEP 42)."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from portage.const import NEWS_LIB_PATH
from portage.news import NewsItem
from portage.util import grabfile
from textual.app import App

from carnage.core.commands_config import is_valid_component
from carnage.core.operation import start_operation
from carnage.core.portage.portageq import ctx
from carnage.core.unix import current_user_in_group

_LANGUAGE_ID = "en"


@dataclass
class News:
    """Represents a repository news item."""

    index: int
    name: str
    repo: str
    date: str
    title: str
    read: bool
    author: str | None = None
    posted: str | None = None
    revision: str | None = None
    format_version: str | None = None
    display_if_installed: str | None = None
    content: str | None = None

    def __str__(self) -> str:
        status: str = "Read" if self.read else "Unread"
        return f"[{self.repo}] [{self.date}] {self.title} ({status})"

    def __repr__(self) -> str:
        return f"News(repo={self.repo!r}, date={self.date!r}, title={self.title!r}, read={self.read})"


def _news_tracking_dir() -> Path:
    """Directory holding eselect's news tracking files."""
    return Path(ctx.settings["EROOT"]) / NEWS_LIB_PATH / "news"


def _unread_file(repo: str) -> Path:
    return _news_tracking_dir() / f"news-{repo}.unread"


def _read_file(repo: str) -> Path:
    return _news_tracking_dir() / f"news-{repo}.read"


def _news_repos() -> list[tuple[str, Path]]:
    """Installed repos shipping a news directory, in repo priority order."""
    repos: list[tuple[str, Path]] = []

    for repo in ctx.settings.repositories:
        news_dir = Path(repo.location) / "metadata" / "news"
        if news_dir.is_dir():
            repos.append((repo.name, news_dir))

    return repos


def _profile_path() -> str | None:
    """
    Return the profile path relative to the profiles base directory, as
    NewsItem.isRelevant() expects (mirrors NewsManager._profile_path logic).
    """
    import os

    portdir: str | None = ctx.portdbapi.repositories.mainRepoLocation()
    if portdir is None:
        return None
    profiles_base: str = portdir + "/profiles/"
    profile = ctx.settings.profile_path
    if not profile:
        return None
    profile = os.path.realpath(profile)
    if profile.startswith(profiles_base):
        return profile[len(profiles_base) :]
    return profile


def _read_tracking_set(path: Path) -> set[str]:
    """Read an eselect news tracking file into a set of item names."""
    if not path.exists():
        return set()
    return set(grabfile(str(path)))


def _parse_news_file(news_path: Path) -> dict[str, str]:
    """Parse a GLEP 42 news file and return its header fields and content."""
    if not news_path.exists():
        return {}

    with open(news_path, encoding="utf-8", errors="replace") as f:
        content = f.read()

    lines = content.split("\n")
    metadata: dict[str, str] = {}
    content_start = 0

    for i, line in enumerate(lines):
        if line.strip() == "":
            content_start = i + 1
            break
        if ":" in line:
            key, value = line.split(":", 1)
            metadata[key.strip().lower().replace("-", "_")] = value.strip()

    metadata["content"] = "\n".join(lines[content_start:]).strip()
    return metadata


def get_news() -> list[News]:
    """
    Get all news items that eselect is currently tracking (unread and read).

    Every installed repo ships its own pair of eselect tracking files
    (news-<repo>.unread / news-<repo>.read) and its own metadata/news
    directory. Only items eselect is actively tracking are shown; relevancy
    is additionally verified via portage's NewsItem.isRelevant().

    Returns:
        List of News objects, unread first, then by date.
    """
    tracked: dict[str, tuple[set[str], set[str]]] = {}

    for repo, _news_dir in _news_repos():
        unread: set[str] = _read_tracking_set(_unread_file(repo))
        read: set[str] = _read_tracking_set(_read_file(repo))

        if unread | read:
            tracked[repo] = (unread, read)

    if not tracked:
        return []

    profile: str | None = _profile_path()
    news_items: list[News] = []
    index = 1

    for repo, news_dir in _news_repos():
        if repo not in tracked:
            continue

        unread, read = tracked[repo]

        for item_dir in sorted(news_dir.iterdir()):
            if not item_dir.is_dir():
                continue

            item_name: str = item_dir.name

            # Only show items eselect is actively tracking.
            if item_name not in unread and item_name not in read:
                continue

            news_file: Path = item_dir / f"{item_name}.{_LANGUAGE_ID}.txt"
            if not news_file.exists():
                continue

            item = NewsItem(str(news_file), item_name)
            if not item.isValid():
                continue
            if not item.isRelevant(ctx.vardbapi, ctx.settings, profile):
                continue

            metadata: dict[str, str] = _parse_news_file(news_file)
            date: str = item_name[:10] if len(item_name) >= 10 else item_name

            news_items.append(
                News(
                    index=index,
                    name=item_name,
                    repo=repo,
                    date=date,
                    title=metadata.get("title", item_name),
                    read=item_name in read,
                    author=metadata.get("author"),
                    posted=metadata.get("posted"),
                    revision=metadata.get("revision"),
                    format_version=metadata.get("news_item_format"),
                    display_if_installed=metadata.get("display_if_installed"),
                    content=metadata.get("content"),
                )
            )
            index += 1

    news_items.sort(key=lambda item: (item.read, item.date))
    return news_items


def mark_news_read(app: App, news_name: str, on_complete: Callable[[bool], None] | None = None) -> None:
    """
    Mark a news item as read.

    The item is identified by name rather than by position: eselect numbers the
    full tracking set while the tab only lists the relevant items, so the two
    index spaces drift apart and a number would mark the wrong item.

    Args:
        app: The Textual App instance
        news_name: Name of the news item to mark as read
        on_complete: Optional callback when operation finishes (receives success bool)
    """
    if not is_valid_component(news_name):
        # A name getopt could read as an option.
        app.notify("Refused to mark a news item with an invalid name.", severity="error")
        return

    start_operation(
        app,
        "news.read",
        args=[news_name],
        default_privilege=not current_user_in_group("portage"),
        on_complete=on_complete,
    )


def mark_all_news_read(app: App, on_complete: Callable[[bool], None] | None = None) -> None:
    """
    Mark all news items as read.

    Args:
        app: The Textual App instance
        on_complete: Optional callback when operation finishes (receives success bool)
    """
    start_operation(
        app,
        "news.read",
        args=["all"],
        default_privilege=not current_user_in_group("portage"),
        on_complete=on_complete,
    )


def purge_read_news(app: App, on_complete: Callable[[bool], None] | None = None) -> None:
    """
    Purge all read news items.

    Purging clears the read tracking file, removing those items from view
    entirely. They will not reappear unless eselect re-adds them as unread.

    Args:
        app: The Textual App instance
        on_complete: Optional callback when operation finishes (receives success bool)
    """
    start_operation(
        app,
        "news.purge",
        default_privilege=not current_user_in_group("portage"),
        on_complete=on_complete,
    )

"""Basic interactions with eix for package management."""

import shutil
import subprocess
from subprocess import CompletedProcess

from carnage.core.process import tracked_run

_remote_cache_available: bool | None = None
_cache_available: bool | None = None


def invalidate_cache() -> None:
    """Forget the cached has_cache() answer so it is probed again."""
    global _cache_available

    _cache_available = None


def is_found() -> bool:
    """
    Check if eix is installed and available.

    Returns:
        True if eix is found, False otherwise
    """
    return shutil.which("eix") is not None


def has_cache() -> bool:
    """
    Check if the local eix cache exists and is valid.

    No longer gates query choice (searches try local first regardless and
    fall back to remote on empty output), but still gates UI state: the
    main screen enables eix tabs on this, and eix-update defaults to
    privilege on it.

    Uses global caching to avoid repeated subprocess calls.

    Returns:
        True if cache exists, False otherwise (including when eix could not be
        run at all)
    """
    global _cache_available

    if _cache_available is None:
        try:
            result = tracked_run(["eix", "-Qq0"], text=True)
        except (subprocess.SubprocessError, OSError):
            result = None

        # A probe that could not run counts as "no cache", same as the remote
        # probe below. Both are invalidated after the matching update command.
        _cache_available = result is not None and result.returncode == 0

    return _cache_available


def invalidate_remote_cache() -> None:
    """Forget the cached has_remote_cache() answer so it is probed again."""
    global _remote_cache_available

    _remote_cache_available = None


def has_remote_cache() -> bool:
    """
    Check if eix remote cache exists and is valid.

    No longer gates query choice (searches fall back to remote on empty
    local output without consulting this), but still gates UI state: the
    overlays tab warns on remote availability, and eix-remote update
    defaults to privilege on it.

    Uses global caching to avoid repeated subprocess calls.

    Returns:
        True if remote cache exists, False otherwise
    """
    global _remote_cache_available

    if _remote_cache_available is None:
        try:
            result = tracked_run(["eix", "-QRq0"], text=True)
        except (subprocess.SubprocessError, OSError):
            result = None

        # A probe that could not run counts as "no remote cache": the non -R
        # commands are always safe, and the answer is invalidated again after
        # the next eix-remote update.
        _remote_cache_available = result is not None and result.returncode == 0

    return _remote_cache_available


def run_xml_query_union(args: list[str]) -> tuple[bytes | None, bytes | None]:
    """
    Run an eix --xml query against both databases, local first.

    Unlike run_xml_query, the remote leg always runs: packages that exist
    in both databases show local rows plus remote-only rows from overlays
    the local tree does not index. Callers merge the two outputs with local
    winning every conflict. Either side may be None (no match or error).
    """
    local: CompletedProcess[bytes] = tracked_run(["eix", "--xml", *args])
    local_out: bytes | None = local.stdout if local.returncode == 0 and local.stdout.strip() else None

    remote: CompletedProcess[bytes] = tracked_run(["eix", "-R", "--xml", *args])
    remote_out: bytes | None = remote.stdout if remote.returncode == 0 and remote.stdout.strip() else None

    return local_out, remote_out

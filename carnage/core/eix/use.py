"""USE flag functionality using eix."""

from subprocess import CompletedProcess

from carnage.core.eix.eix import has_remote_cache
from carnage.core.process import tracked_run


def get_all_useflags() -> list[str]:
    """
    Get all available USE flags from eix.

    Deliberately prefers the remote cache when available, like the overlay
    package counts: this enumerates the global flag universe for the USE
    tab's search corpus, where coverage matters more than freshness, and its
    output is never empty locally so a fallback could never trigger.

    Returns:
        List of USE flag names

    Raises:
        subprocess.CalledProcessError: If eix command fails with both attempts
    """
    # Build command based on remote cache availability
    if has_remote_cache():
        cmd: list[str] = ["eix", "-R", "--print-all-useflags"]
    else:
        cmd = ["eix", "--print-all-useflags"]

    result: CompletedProcess[str] = tracked_run(cmd, capture_output=True, text=True, check=True)

    # Parse output - one USE flag per line
    raw_useflags: list[str] = []
    for line in result.stdout.strip().split("\n"):
        raw_useflags.append(line)

    # Clean and filter USE flags
    cleaned_useflags: list[str] = []
    seen_flags: set[str] = set()

    for flag in raw_useflags:
        # Remove special characters from start and end
        # Common special chars: + ! ? * (used as modifiers in eix output)
        cleaned_flag: str = flag

        # Remove leading special characters
        while cleaned_flag and cleaned_flag[0] in "+!?*":
            cleaned_flag = cleaned_flag[1:]

        # Remove trailing special characters
        while cleaned_flag and cleaned_flag[-1] in "+!?*":
            cleaned_flag = cleaned_flag[:-1]

        # Skip if nothing left after cleaning
        if not cleaned_flag:
            continue

        # Skip flags that are only numbers or still contain only special chars
        if not any(c.isalnum() for c in cleaned_flag):
            continue

        # Add to result if not already seen (avoid duplicates)
        if cleaned_flag not in seen_flags:
            seen_flags.add(cleaned_flag)
            cleaned_useflags.append(cleaned_flag)

    return cleaned_useflags

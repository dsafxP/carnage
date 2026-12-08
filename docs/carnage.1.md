% CARNAGE(1) | User Commands

# NAME
**carnage** - TUI front-end for Portage and eix

# SYNOPSIS
**carnage** [*OPTIONS*]

# DESCRIPTION
**carnage** is a terminal user interface (TUI) front-end for **Portage** and **eix**.
Its goal is to centralize common Gentoo package management tasks in a unified, efficient, and user-friendly interface.

carnage is not meant to compete in feature completeness with the command line.
It is dedicated to providing an intuitive browsing and inspection environment rather than replacing emerge or eix directly.

Internally, carnage integrates with Portage and eix, adding a backend for extended functionality and caching beyond what the command line provides.

eix is not strictly necessary, and carnage can function without it for every other feature unrelated to packages.

Since eix is used for several operations internally, having a remote cache is important to have all options available. Optimizing eix will accelerate carnage at the same time.

# OPTIONS
| Option              | Description                                                                  |
|---------------------|------------------------------------------------------------------------------|
| -h, \-\-help        | Show help message and exit.                                                  |
| -V, \-\-version     | Show version information and exit.                                           |
| -c, \-\-config FILE | Path to configuration file.                                                  |
| -\-css FILE         | Path to custom Textual CSS file. Defaults to `~/.config/carnage/custom.tcss` |

# CONFIGURATION
A default configuration file is automatically generated at: `~/.config/carnage/carnage.toml`

It is automatically reset to default when a key is missing or is unparseable.

Additionally, a empty command override configuration file is automatically generated at: `~/.config/carnage/commands.toml`

It allows advanced users to override the exact commands executed for various operations, including adding custom flags, changing environment variables, or even replacing the underlying tools entirely.

Variables `$1`, `$2`, etc. are replaced with arguments passed by carnage. The `privilege` field controls whether the command needs escalation (uses `privilege_backend` when `true`). The `environment` field sets additional environment variables for that command only.

This file is intended for advanced users only; incorrect configurations may cause operations to fail in unexpected ways.

## privilege\_backend

`privilege_backend` is a top-level key of `commands.toml` and names the tool used to escalate privileged commands.

| Value                    | Behaviour                                                                                                                   |
|--------------------------|-----------------------------------------------------------------------------------------------------------------------------|
| `["run0"]`, `["pkexec"]` | Use that tool. Several entries are kept in order until one is available.                                                     |
| not present              | Detected at start-up: `run0`, `pkexec`, `sudo`, `doas` are tried in that order, and the result is written back to the file.   |
| `[]`                     | Escalation is disabled: privileged commands run with your own privileges, which almost never works for `emerge`.             |

When no tool from the list is installed, commands marked `privilege = true` are left unprivileged rather than failing at start-up, so a silent downgrade is worth checking for if operations begin to be refused.

The main configuration file uses the [TOML](https://toml.io/) format and contains the following sections and options:

## [global]

| Key                   | Type   | Description                                                                          | Default        |
|-----------------------|--------|--------------------------------------------------------------------------------------|----------------|
| theme                 | string | User interface theme name. Recommended to change through the UI.                     | "textual-dark" |
| compact_mode          | bool   | Reduce visual spacing for higher density.                                            | false          |
| ignore_warnings       | bool   | Suppress warnings.                                                                   | false          |


## [browse]

| Key                | Type   | Description                                                             | Default       |
|--------------------|--------|-------------------------------------------------------------------------|---------------|
| minimum_characters | int    | Minimum number of characters before initiating search.                  | 3             |
| syntax_style       | string | Pygments style to use for ebuild syntax highlighting.                   | "github-dark" |
| expand             | bool   | Expand all tree nodes automatically in dependencies or installed files. | true          |
| depth              | int    | Dependency tree depth limit.                                            | 1             |

**Package search in the "Browse" tab supports searching flags directly.**
For example, searching for \-\-installed will display all installed packages, ignoring search_flags defined in the configuration.

## [overlays]

| Key                    | Type   | Description                                        | Default                                            |
|------------------------|--------|----------------------------------------------------|----------------------------------------------------|
| skip_package\_counting | bool   | Skip counting packages for faster overlay loading. | false                                              |
| cache_max\_age         | int    | Maximum overlay cache age (hours).                 | 72                                                 |
| overlay_source         | string | URL to fetch overlay metadata.                     | "https://api.gentoo.org/overlays/repositories.xml" |

## [use]

| Key                | Type | Description                                       | Default |
|--------------------|------|---------------------------------------------------|---------|
| minimum_characters | int  | Minimum characters before USE flag search starts. | 3       |
| cache_max\_age     | int  | Maximum USE flag cache age (hours).               | 96      |

## [logging]

| Key            | Type | Description                                                          | Default |
|----------------|------|----------------------------------------------------------------------|---------|
| automatic_pane | bool | Automatically open the logging output pane when executing a command. | true    |

All user-facing commands logs are stored at: `~/.local/state/carnage/log/`

# BINDINGS
Bindings are available for each button in a tab.

## Global

| Key    | Description           |
|--------|-----------------------|
| ctrl+l | Toggle log view pane. |
| ctrl+t | Toggle details pane.  |

## Log pane

Only while the log view pane is focused.

| Key | Description        |
|-----|--------------------|
| Del | Clear log output.  |

## News

| Key | Description                 |
|-----|-----------------------------|
| r   | Mark selected news as read. |
| a   | Mark all news as read.      |
| p   | Purge all read news.        |

## Browse

| Key | Description                                         |
|-----|-----------------------------------------------------|
| e   | Emerge (install) selected package.                  |
| c   | Depclean (uninstall) selected package.              |
| w   | Deselect (remove from @world set) selected package. |
| n   | Don't replace (add to @world set) selected package. |

Selecting a text file in the Installed Files tab prints a preview to
the operation log (binaries, symlinks and directories are skipped).

## Overlays

| Key | Description                            |
|-----|----------------------------------------|
| r   | Remove selected overlay.               |
| e   | Enable and then sync selected overlay. |
| s   | Sync selected overlay.                 |

# SEE ALSO
**emerge**(1), **eix**(1), **portage**(5)

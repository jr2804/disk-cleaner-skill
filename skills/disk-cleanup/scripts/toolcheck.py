#!/usr/bin/env python3
"""Report which cleanup tools are installed and how each one can be installed.

The order of preference is always: use what is already installed system-wide,
then mise (which also provides uv/uvx, bun/bunx, npm/npx, Go, Cargo and
GitHub/GitLab/Forgejo release backends), then a package manager that is already
on the machine, then a system package manager or a portable download.
`references/tools.md` explains the same catalogue for humans and agents.

Examples:
    uv run scripts/toolcheck.py
    uv run scripts/toolcheck.py --json
    uv run scripts/toolcheck.py --install gdu --yes
"""

# /// script
# requires-python = ">=3.13"
# dependencies = ["dclean"]
#
# [tool.uv.sources]
# dclean = { path = ".", editable = true }
# ///

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from dclean import sysinfo, text

CHANNELS = ("mise", "uv", "npx", "go", "cargo", "winget", "scoop", "choco", "brew", "apt", "dnf", "pacman")
UNPRIVILEGED = ("mise", "go", "cargo", "winget", "scoop")


@dataclass(frozen=True)
class Tool:
    """One tool, its executables and every install channel that carries it."""

    name: str
    purpose: str
    exes: tuple[str, ...] = ()
    paths: tuple[str, ...] = ()
    mise: str = ""
    uv: str = ""
    npx: str = ""
    go: str = ""
    cargo: str = ""
    winget: str = ""
    scoop: str = ""
    choco: str = ""
    brew: str = ""
    apt: str = ""
    dnf: str = ""
    pacman: str = ""
    url: str = ""


TOOLS: tuple[Tool, ...] = (
    Tool(
        "everything",
        "index-based file search (es.exe); fastest way to find folders by name on Windows",
        exes=("es", "es.exe"),
        paths=(r"%LOCALAPPDATA%\Microsoft\WinGet\Links\es.exe", r"%ProgramFiles%\Everything\es.exe"),
        winget="voidtools.Everything.Cli",
        scoop="everything-cli",
        choco="es",
        url="https://www.voidtools.com/",
    ),
    Tool(
        "wiztree",
        "Windows disk usage analyser with CSV export (reads the NTFS index)",
        exes=("WizTree64", "WizTree"),
        paths=(r"%ProgramFiles%\WizTree\WizTree64.exe", r"%USERPROFILE%\.wiztree\WizTree64.exe"),
        winget="AntibodySoftware.WizTree",
        url="https://diskanalyzer.com/",
    ),
    Tool(
        "treesize-free",
        "Windows disk usage analyser with a graphical tree",
        winget="JAMSoftware.TreeSize.Free",
        url="https://www.jam-software.com/treesize_free",
    ),
    Tool("windirstat", "Windows disk usage analyser with a treemap", winget="WinDirStat.WinDirStat", url="https://windirstat.net/"),
    Tool(
        "bleachbit",
        "cross-platform cleaner with its own rule set",
        exes=("bleachbit",),
        winget="BleachBit.BleachBit",
        choco="bleachbit",
        brew="bleachbit",
        apt="bleachbit",
        dnf="bleachbit",
        pacman="bleachbit",
        url="https://www.bleachbit.org/",
    ),
    Tool(
        "dismpp",
        "DISM++ graphical front end for component store and update cleanup",
        winget="ChuyuTeam.DISM++",
        url="https://github.com/Chuyu-Team/Dism-Multi-language",
    ),
    Tool("ncdu", "ncurses disk usage browser", exes=("ncdu",), brew="ncdu", apt="ncdu", dnf="ncdu", pacman="ncdu"),
    Tool(
        "gdu",
        "fast TUI disk usage analyser (Go)",
        exes=("gdu",),
        mise="aqua:dundee/gdu",
        go="github.com/dundee/gdu/v5/cmd/gdu@latest",
        winget="dundee.gdu",
        scoop="gdu",
        brew="gdu",
        apt="gdu",
        dnf="gdu",
        pacman="gdu",
        url="https://github.com/dundee/gdu",
    ),
    Tool(
        "dust",
        "du with a tree view (Rust)",
        exes=("dust",),
        mise="aqua:bootandy/dust",
        cargo="du-dust",
        winget="bootandy.dust",
        scoop="dust",
        brew="dust",
        apt="du-dust",
        dnf="du-dust",
        pacman="dust",
        url="https://github.com/bootandy/dust",
    ),
    Tool(
        "duf",
        "disk usage and free space overview (Go)",
        exes=("duf",),
        mise="aqua:muesli/duf",
        go="github.com/muesli/duf@latest",
        winget="muesli.duf",
        scoop="duf",
        brew="duf",
        apt="duf",
        dnf="duf",
        pacman="duf",
        url="https://github.com/muesli/duf",
    ),
    Tool(
        "dua",
        "parallel disk usage analyser (Rust)",
        exes=("dua",),
        mise="aqua:Byron/dua-cli",
        cargo="dua-cli",
        brew="dua-cli",
        url="https://github.com/Byron/dua",
    ),
    Tool("diskonaut", "terminal disk space navigator (Rust)", exes=("diskonaut",), cargo="diskonaut", brew="diskonaut"),
    Tool("erdtree", "tree view with sizes, respects .gitignore (Rust)", exes=("erd",), cargo="erdtree", brew="erdtree"),
    Tool(
        "broot",
        "interactive folder browser with sizes (Rust)",
        exes=("broot",),
        mise="github:canop/broot",
        cargo="broot",
        brew="broot",
        apt="broot",
        dnf="broot",
        pacman="broot",
        url="https://dystroy.org/broot/",
    ),
    Tool(
        "ripgrep",
        "fast recursive search",
        exes=("rg",),
        mise="aqua:BurntSushi/ripgrep",
        cargo="ripgrep",
        winget="BurntSushi.ripgrep.MSVC",
        scoop="ripgrep",
        choco="ripgrep",
        brew="ripgrep",
        apt="ripgrep",
        dnf="ripgrep",
        pacman="ripgrep",
    ),
    Tool(
        "fd",
        "fast file finder",
        exes=("fd", "fdfind"),
        mise="aqua:sharkdp/fd",
        cargo="fd-find",
        winget="sharkdp.fd",
        scoop="fd",
        brew="fd",
        apt="fd-find",
        dnf="fd-find",
        pacman="fd",
    ),
    Tool(
        "jq",
        "JSON processor for plan files",
        exes=("jq",),
        mise="aqua:jqlang/jq",
        go="github.com/jqlang/jq@latest",
        winget="jqlang.jq",
        scoop="jq",
        choco="jq",
        brew="jq",
        apt="jq",
        dnf="jq",
        pacman="jq",
    ),
    Tool(
        "7zip",
        "archive tool",
        exes=("7z", "7za"),
        mise="aqua:ip7z/7zip",
        winget="7zip.7zip",
        scoop="7zip",
        choco="7zip",
        brew="p7zip",
        apt="p7zip-full",
        dnf="p7zip",
        pacman="p7zip",
    ),
    Tool(
        "python",
        "runs the scripts of this skill (uv can fetch it)",
        exes=("python", "python3", "py"),
        mise="python",
        uv="uv python install 3.13",
        winget="Python.Python.3.13",
        scoop="python",
        brew="python",
        apt="python3",
        dnf="python3",
        pacman="python",
    ),
    Tool(
        "uv",
        "runs the PEP 723 scripts of this skill",
        exes=("uv", "uvx"),
        mise="aqua:astral-sh/uv",
        winget="astral-sh.uv",
        scoop="uv",
        brew="uv",
        url="https://docs.astral.sh/uv/",
    ),
    Tool("bun", "JavaScript runtime and package runner (bunx)", exes=("bun", "bunx"), mise="bun", winget="Oven-sh.Bun", scoop="bun", url="https://bun.sh/"),
    Tool(
        "node",
        "Node.js with npm and npx",
        exes=("node", "npm", "npx"),
        mise="node",
        winget="OpenJS.NodeJS",
        scoop="nodejs",
        choco="nodejs",
        brew="node",
        apt="nodejs npm",
        dnf="nodejs",
        pacman="nodejs",
    ),
    Tool("pnpm", "pnpm package manager (store prune)", exes=("pnpm",), mise="aqua:pnpm/pnpm", npx="pnpm", winget="pnpm.pnpm", scoop="pnpm", brew="pnpm"),
    Tool("yarn", "Yarn package manager", exes=("yarn",), mise="npm:@yarnpkg/cli-dist", npx="yarn", winget="Yarn.Yarn", scoop="yarn", brew="yarn"),
    Tool("go", "Go toolchain (go install)", exes=("go",), mise="go", winget="GoLang.Go", scoop="go", brew="go", apt="golang-go", dnf="golang", pacman="go"),
    Tool(
        "rust",
        "Rust toolchain with Cargo (cargo install)",
        exes=("cargo", "rustc"),
        mise="rust",
        winget="Rustlang.Rustup",
        scoop="rustup",
        brew="rust",
        apt="cargo",
        dnf="cargo",
        pacman="cargo",
    ),
    Tool(
        "powershell",
        "PowerShell 7 (pwsh); Windows PowerShell is always present",
        exes=("pwsh",),
        mise="aqua:PowerShell/PowerShell",
        winget="Microsoft.PowerShell",
        scoop="pwsh",
        choco="powershell-core",
        brew="powershell",
        url="https://github.com/PowerShell/PowerShell",
    ),
    Tool("git", "version control (git gc, git worktree)", exes=("git",), winget="Git.Git", scoop="git", brew="git", apt="git", dnf="git", pacman="git"),
    Tool("gh", "GitHub CLI", exes=("gh",), mise="aqua:cli/cli", winget="GitHub.cli", scoop="gh", brew="gh", apt="gh", dnf="gh", pacman="github-cli"),
    Tool("mise", "tool version manager and task runner", exes=("mise",), winget="jdx.mise", brew="mise", url="https://mise.jdx.dev/"),
    Tool("rimraf", "cross-platform recursive delete for Node projects", npx="rimraf"),
    Tool("npkill", "interactive finder and cleaner for node_modules", npx="npkill"),
    Tool(
        "smartctl",
        "drive health (SMART)",
        exes=("smartctl",),
        winget="smartmontools.smartmontools",
        scoop="smartmontools",
        choco="smartmontools",
        brew="smartmontools",
        apt="smartmontools",
        dnf="smartmontools",
        pacman="smartmontools",
    ),
    Tool("crystaldiskinfo", "drive health (graphical)", winget="CrystalDewWorld.CrystalDiskInfo"),
    Tool(
        "restic",
        "encrypted backup tool",
        exes=("restic",),
        mise="aqua:restic/restic",
        go="github.com/restic/restic/cmd/restic@latest",
        winget="restic.restic",
        scoop="restic",
        brew="restic",
        apt="restic",
        dnf="restic",
        pacman="restic",
    ),
    Tool(
        "rclone",
        "cloud storage sync",
        exes=("rclone",),
        mise="aqua:rclone/rclone",
        go="github.com/rclone/rclone@latest",
        winget="Rclone.Rclone",
        scoop="rclone",
        brew="rclone",
        apt="rclone",
        dnf="rclone",
        pacman="rclone",
    ),
    Tool(
        "syncthing",
        "peer-to-peer folder sync",
        exes=("syncthing",),
        mise="aqua:syncthing/syncthing",
        winget="Syncthing.Syncthing",
        scoop="syncthing",
        brew="syncthing",
        apt="syncthing",
        dnf="syncthing",
        pacman="syncthing",
    ),
    Tool("everything-mcp", "MCP server for Everything (uses es.exe)", uv="everything-mcp", url="https://github.com/elis132/everything-mcp"),
    Tool(
        "mcp-server-everything-search",
        "MCP server for Everything (uses the SDK DLL)",
        uv="mcp-server-everything-search",
        url="https://github.com/mamertofabian/mcp-everything-search",
    ),
    Tool("wsl", "Windows Subsystem for Linux", exes=("wsl",), winget="Microsoft.WSL"),
    Tool("docker", "Docker CLI", exes=("docker",), winget="Docker.DockerDesktop", brew="docker", apt="docker.io", dnf="docker", pacman="docker"),
)


@dataclass
class Report:
    """Detection and install options for one tool."""

    name: str
    purpose: str
    found: str = ""
    options: list[str] = field(default_factory=list)
    url: str = ""


def _expand(path: str) -> str:
    return os.path.expandvars(os.path.expanduser(path))


def _outside_venv(path: str) -> bool:
    """False for executables that only exist in the ephemeral uv environment."""
    if sys.prefix == sys.base_prefix:
        return True
    return not os.path.normcase(os.path.abspath(path)).startswith(os.path.normcase(os.path.abspath(sys.prefix)) + os.sep)


def _locate(tool: Tool) -> str:
    for exe in tool.exes:
        found = shutil.which(exe)
        if found and _outside_venv(found):
            return found
    for candidate in tool.paths:
        expanded = _expand(candidate)
        if os.path.isfile(expanded):
            return expanded
    return ""


def _channel_command(channel: str, value: str) -> str:
    match channel:
        case "mise":
            return f"mise use -g {value}"
        case "uv":
            return f"uvx {value}" if " " not in value else value
        case "npx":
            return f"bunx {value} (or npx {value})"
        case "go":
            return f"go install {value}"
        case "cargo":
            return f"cargo install {value}"
        case "winget":
            return f"winget install --id {value} --exact --accept-package-agreements --accept-source-agreements"
        case "scoop":
            return f"scoop install {value}"
        case "choco":
            return f"choco install {value} -y"
        case "brew":
            return f"brew install {value}"
        case "apt":
            return f"sudo apt-get install -y {value}"
        case "dnf":
            return f"sudo dnf install -y {value}"
        case "pacman":
            return f"sudo pacman -S --noconfirm {value}"
    return value


def _channel_ready(channel: str) -> bool:
    probes = {
        "mise": "mise",
        "uv": "uv",
        "npx": "bun",
        "go": "go",
        "cargo": "cargo",
        "winget": "winget",
        "scoop": "scoop",
        "choco": "choco",
        "brew": "brew",
        "apt": "apt-get",
        "dnf": "dnf",
        "pacman": "pacman",
    }
    if channel == "npx" and not shutil.which("bun"):
        return bool(shutil.which("npx"))
    return bool(shutil.which(probes[channel]))


def inspect(tool: Tool) -> Report:
    """Detect one tool and list its install options, ready channels first."""
    report = Report(tool.name, tool.purpose, _locate(tool), [], tool.url)
    if report.found:
        return report
    ready = [channel for channel in CHANNELS if getattr(tool, channel) and _channel_ready(channel)]
    later = [channel for channel in CHANNELS if getattr(tool, channel) and channel not in ready]
    report.options = [f"{channel}: {_channel_command(channel, getattr(tool, channel))}" for channel in ready + later]
    if tool.url:
        report.options.append(f"download: {tool.url}")
    return report


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", action="store_true", help="print JSON instead of tables")
    parser.add_argument("--all", action="store_true", help="list every tool, installed or not")
    parser.add_argument("--install", metavar="TOOL", help="install one tool through the first ready channel")
    parser.add_argument("--via", metavar="CHANNEL", choices=CHANNELS, help="force a channel for --install")
    parser.add_argument("--yes", action="store_true", help="run the install command (without it the command is only printed)")
    args = parser.parse_args(argv)

    if args.install:
        tool = next((item for item in TOOLS if item.name == args.install), None)
        if tool is None:
            print(f"unknown tool: {args.install} (see --all)")
            return 2
        found = _locate(tool)
        if found:
            print(f"{tool.name} is already installed: {found}")
            return 0
        channels = [args.via] if args.via else [channel for channel in CHANNELS if getattr(tool, channel) and _channel_ready(channel)]
        if not channels:
            print(f"no package manager for {tool.name} is installed; see references/tools.md")
            return 1
        channel = channels[0]
        command = _channel_command(channel, getattr(tool, channel))
        if channel in ("uv", "npx"):
            print(f"{tool.name} needs no installation; run it with: {command}")
            return 0
        if not args.yes or channel not in UNPRIVILEGED:
            print(f"run this yourself ({channel}): {command}")
            return 0
        print(f"running: {command}")
        return subprocess.run(command, shell=True, check=False).returncode  # noqa: S602

    reports = [inspect(tool) for tool in TOOLS]
    if args.json:
        print(text.dumps({"os": sysinfo.os_name(), "tools": [asdict(report) for report in reports]}))
        return 0
    installed = [report for report in reports if report.found]
    missing = [report for report in reports if not report.found]
    print(f"disk-cleanup toolcheck  {sysinfo.os_description()}")
    print()
    print(f"installed ({len(installed)})")
    print(text.md_table(["tool", "path", "purpose"], [[r.name, r.found, r.purpose] for r in installed]))
    print()
    essential = [r for r in missing if r.name in ("everything", "uv", "python")]
    wanted = missing if args.all else essential
    print(f"not installed ({len(missing)})")
    for report in wanted:
        print(f"- {report.name}: {report.purpose}")
        for option in report.options:
            print(f"    {option}")
    if not args.all and len(missing) > len(wanted):
        print(f"({len(missing) - len(wanted)} optional tools are not installed either; --all lists them with their install options)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

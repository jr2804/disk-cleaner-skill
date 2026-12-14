"""The cleanup catalogue: what may be proposed, at which risk, and how.

A :class:`Rule` is one known location. The scanner measures the rules of the
current operating system, the cleaner re-derives them before it touches
anything, and `scan.py --rules` prints them. Tiers:

- `safe`    regenerates by itself, no user-visible loss (temp files, logs)
- `rebuild` safe to delete but costs time or bandwidth to get back (caches)
- `review`  only the user can judge; real data or functionality may be lost
- `manual`  report only: the owning application or tool does the removal
- `system`  operating-system change that needs elevation and a supported tool

Paths are templates: `{HOME}`, `{USERPROFILE}`, `{LOCALAPPDATA}`, `{APPDATA}`,
`{LOCALLOW}`, `{TEMP}`, `{SYSTEMDRIVE}`, `{WINDIR}`, `{PROGRAMDATA}`,
`{PROGRAMFILES}`, `{PROGRAMFILES_X86}` and `{DRIVE}` (one instance per volume).
A `*` component is expanded as a glob. Paths were taken from the projects
credited in `references/credits.md` and from vendor documentation; nothing here
is a guess at a command line.
"""

from __future__ import annotations

import glob
import os
import sys
from dataclasses import dataclass

TIERS = ("safe", "rebuild", "review", "manual", "system")
TIER_LABEL = {
    "safe": "safe",
    "rebuild": "rebuild",
    "review": "review",
    "manual": "manual",
    "system": "system",
}
DELETABLE_TIERS = ("safe", "rebuild", "review")


@dataclass(frozen=True)
class Rule:
    """One known cleanable location."""

    id: str
    title: str
    tier: str
    paths: tuple[str, ...]
    what: str
    cost: str
    admin: bool = False
    native: tuple[str, ...] = ()
    since_boot: bool = False
    guards: tuple[str, ...] = ()
    file_glob: str = ""
    recursive: bool = True
    command: str = ""
    relocate: str = ""
    measure: bool = True


@dataclass(frozen=True)
class ArtifactRule:
    """A directory name that is a rebuildable build or dependency output.

    Found by name while walking (or through the Everything index), never by a
    fixed path. `manifests` are files that must sit next to the directory for
    the `tier` to apply; without one the directory stays `tier_without_manifest`.
    """

    id: str
    title: str
    names: tuple[str, ...]
    tier: str
    what: str
    cost: str
    rebuild: str = ""
    manifests: tuple[str, ...] = ()
    tier_without_manifest: str = "review"
    guards: tuple[str, ...] = ()


def _r(rule_id: str, title: str, tier: str, paths: str | list[str], what: str, cost: str, **kwargs: object) -> Rule:
    return Rule(rule_id, title, tier, tuple([paths] if isinstance(paths, str) else paths), what, cost, **kwargs)  # type: ignore[arg-type]


_W = "{WINDIR}"
_L = "{LOCALAPPDATA}"
_A = "{APPDATA}"
_U = "{USERPROFILE}"
_P = "{PROGRAMDATA}"

WINDOWS_RULES: tuple[Rule, ...] = (
    # ---- safe: regenerates by itself -------------------------------------------------
    _r(
        "win.user-temp",
        "User temporary files",
        "safe",
        ["{TEMP}", _L + r"\Temp"],
        "temporary files of the current user",
        "none; programs recreate what they need",
        since_boot=True,
    ),
    _r(
        "win.windows-temp",
        "Windows temporary files",
        "safe",
        _W + r"\Temp",
        "system temporary files",
        "none; a running installer may need a restart",
        admin=True,
        since_boot=True,
    ),
    _r(
        "win.squirrel-temp",
        "Electron installer leftovers",
        "safe",
        _L + r"\SquirrelTemp",
        "update leftovers of Electron apps (Discord, Slack, Teams)",
        "none; close those apps first",
        since_boot=True,
        guards=("discord.exe", "slack.exe", "teams.exe"),
    ),
    _r("win.inet-cache", "Legacy web cache", "safe", _L + r"\Microsoft\Windows\INetCache", "web cache of legacy Windows apps", "none; pages load again"),
    _r(
        "win.cryptnet-cache",
        "Certificate revocation cache",
        "safe",
        "{LOCALLOW}" + r"\Microsoft\CryptnetUrlCache",
        "cached certificate chain and revocation data",
        "none; Windows fetches it again",
    ),
    _r("win.store-app-temp", "Store app temporary files", "safe", _L + r"\Packages\*\AC\Temp", "temporary folders of Store apps", "none; apps recreate them"),
    _r(
        "win.windows-logs",
        "Windows setup and servicing logs",
        "safe",
        [_W + r"\Logs", _W + r"\Debug", _W + r"\Panther"],
        "setup, update and servicing logs",
        "loses update history; keep while troubleshooting",
        admin=True,
    ),
    _r(
        "win.wer-user",
        "Error reports (user)",
        "safe",
        _L + r"\Microsoft\Windows\WER",
        "Windows Error Reporting archives and queues",
        "loses crash reports of your apps",
    ),
    _r(
        "win.wer-machine",
        "Error reports (machine)",
        "safe",
        _P + r"\Microsoft\Windows\WER",
        "Windows Error Reporting archives for all users",
        "loses crash reports",
        admin=True,
    ),
    _r(
        "win.crash-dumps",
        "Application crash dumps",
        "safe",
        _L + r"\CrashDumps",
        "crash dumps of desktop applications",
        "loses crash diagnostics",
        file_glob="*.dmp",
    ),
    _r("win.minidumps", "Windows minidumps", "safe", _W + r"\Minidump", "small kernel crash dumps", "loses blue-screen diagnostics", admin=True),
    # ---- rebuild: safe, but costs time or bandwidth ---------------------------------
    _r(
        "win.browser-cache",
        "Browser caches",
        "rebuild",
        [
            _L + r"\Google\Chrome\User Data\*\Cache",
            _L + r"\Google\Chrome\User Data\*\Code Cache",
            _L + r"\Google\Chrome\User Data\*\GPUCache",
            _L + r"\Microsoft\Edge\User Data\*\Cache",
            _L + r"\Microsoft\Edge\User Data\*\Code Cache",
            _L + r"\Microsoft\Edge\User Data\*\GPUCache",
            _L + r"\BraveSoftware\Brave-Browser\User Data\*\Cache",
            _L + r"\BraveSoftware\Brave-Browser\User Data\*\Code Cache",
            _L + r"\BraveSoftware\Brave-Browser\User Data\*\GPUCache",
            _L + r"\Mozilla\Firefox\Profiles\*\cache2",
            _L + r"\Mozilla\Firefox\Profiles\*\startupCache",
            _A + r"\Mozilla\Firefox\Profiles\*\cache2",
        ],
        "HTTP, code and GPU caches of Chrome, Edge, Brave and Firefox (no logins, cookies or offline data)",
        "sites load slower once; logins stay",
        guards=("chrome.exe", "msedge.exe", "brave.exe", "firefox.exe"),
    ),
    _r(
        "win.electron-cache",
        "Chat app caches",
        "rebuild",
        [
            _A + r"\discord\Cache",
            _A + r"\discord\Code Cache",
            _A + r"\discord\GPUCache",
            _A + r"\Microsoft\Teams\Cache",
            _A + r"\Microsoft\Teams\Code Cache",
            _A + r"\Microsoft\Teams\GPUCache",
            _A + r"\Slack\Cache",
            _A + r"\Slack\Code Cache",
            _A + r"\Slack\GPUCache",
        ],
        "caches of Discord, Teams and Slack",
        "images and attachments load again",
        guards=("discord.exe", "teams.exe", "slack.exe"),
    ),
    _r(
        "win.vscode-cache",
        "Editor caches",
        "rebuild",
        [
            _A + r"\Code\CachedData",
            _A + r"\Code\Cache",
            _A + r"\Code\Code Cache",
            _A + r"\Code\GPUCache",
            _A + r"\Code\logs",
            _A + r"\Cursor\CachedData",
            _A + r"\Cursor\Cache",
            _A + r"\Cursor\Code Cache",
            _A + r"\Cursor\GPUCache",
        ],
        "caches and logs of VS Code and Cursor",
        "first start after cleanup recompiles caches",
        guards=("code.exe", "cursor.exe"),
    ),
    _r(
        "win.thumbnail-cache",
        "Thumbnail cache",
        "rebuild",
        _L + r"\Microsoft\Windows\Explorer",
        "Explorer thumbnail databases",
        "thumbnails rebuild when folders are opened",
        file_glob="thumbcache_*.db",
        recursive=False,
    ),
    _r(
        "win.shader-cache",
        "Shader caches",
        "rebuild",
        [
            _L + r"\D3DSCache",
            _L + r"\NVIDIA\DXCache",
            _L + r"\NVIDIA\GLCache",
            _L + r"\AMD\DxCache",
            _L + r"\Intel\ShaderCache",
            _P + r"\NVIDIA Corporation\NV_Cache",
        ],
        "compiled DirectX, OpenGL and Vulkan shaders",
        "games stutter once while shaders recompile",
    ),
    _r(
        "win.store-app-cache",
        "Store app caches",
        "rebuild",
        [_L + r"\Packages\*\AC\INetCache"],
        "cache folders of Store apps",
        "apps refill them",
    ),
    _r(
        "win.wechat-cache",
        "WeChat media cache",
        "rebuild",
        [
            _U + r"\Documents\WeChat Files\*\FileStorage\Cache",
            _U + r"\Documents\WeChat Files\*\FileStorage\Applet",
            _U + r"\Documents\WeChat Files\*\FileStorage\Temp",
        ],
        "cached pictures, videos and mini-program data of WeChat",
        "media in old chats may have to be downloaded again",
        guards=("wechat.exe", "weixin.exe"),
    ),
    _r(
        "win.windows-update-cache",
        "Windows Update downloads",
        "rebuild",
        _W + r"\SoftwareDistribution\Download",
        "update packages already installed or superseded",
        "updates download again; skip while Windows Update is busy",
        admin=True,
    ),
    _r(
        "win.delivery-optimization",
        "Delivery Optimization cache",
        "rebuild",
        [
            _P + r"\Microsoft\Windows\DeliveryOptimization\Cache",
            _W + r"\ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows\DeliveryOptimization\Cache",
        ],
        "update and Store content shared with other PCs",
        "content downloads again",
        admin=True,
        native=("powershell", "-NoProfile", "-Command", "Delete-DeliveryOptimizationCache -IncludePinnedFiles -Force"),
    ),
    _r(
        "win.nvidia-ota",
        "NVIDIA update downloads",
        "rebuild",
        _P + r"\NVIDIA Corporation\NVIDIA App\UpdateFramework\ota-artifacts",
        "downloaded NVIDIA App and driver packages",
        "drivers download again when needed",
        admin=True,
    ),
    _r(
        "win.pip-cache",
        "pip cache",
        "rebuild",
        "{PIPCACHE}",
        "downloaded Python wheels",
        "packages download again",
        native=("{PYTHON}", "-m", "pip", "cache", "purge"),
        relocate="set PIP_CACHE_DIR to another drive",
    ),
    _r(
        "win.uv-cache",
        "uv cache",
        "rebuild",
        "{UVCACHE}",
        "downloaded Python packages and interpreters",
        "packages and Python builds download again",
        native=("uv", "cache", "prune"),
        relocate="set UV_CACHE_DIR to another drive",
    ),
    _r(
        "win.npm-cache",
        "npm cache",
        "rebuild",
        "{NPMCACHE}" + r"\_cacache",
        "downloaded npm packages",
        "packages download again",
        native=("npm", "cache", "verify"),
        relocate="npm config set cache <drive>\\npm",
    ),
    _r(
        "win.npx-cache",
        "npx temporary packages",
        "rebuild",
        "{NPMCACHE}" + r"\_npx",
        "one-off execution environments created by npx",
        "npx downloads them again; check no npx run is active",
        relocate="npm config set cache <drive>\\npm",
    ),
    _r(
        "win.pnpm-store",
        "pnpm store",
        "rebuild",
        _L + r"\pnpm\store",
        "content-addressed package store",
        "packages download again",
        native=("pnpm", "store", "prune"),
        relocate="pnpm config set store-dir <drive>\\pnpm",
    ),
    _r(
        "win.yarn-cache",
        "Yarn cache",
        "rebuild",
        _L + r"\Yarn\Cache",
        "downloaded Yarn packages",
        "packages download again",
        relocate="yarn config set cache-folder <drive>\\yarn",
    ),
    _r(
        "win.bun-cache",
        "Bun cache",
        "rebuild",
        "{BUNCACHE}",
        "downloaded Bun packages",
        "packages download again",
        relocate="set BUN_INSTALL_CACHE_DIR to another drive",
    ),
    _r(
        "win.nuget-cache",
        "NuGet package cache",
        "rebuild",
        "{NUGETPACKAGES}",
        "downloaded .NET packages",
        "packages download again",
        native=("dotnet", "nuget", "locals", "all", "--clear"),
        relocate="set NUGET_PACKAGES to another drive",
    ),
    _r(
        "win.gradle-cache",
        "Gradle caches",
        "rebuild",
        ["{GRADLEHOME}" + r"\caches", "{GRADLEHOME}" + r"\wrapper\dists"],
        "Gradle build caches and downloaded distributions",
        "dependencies and Gradle itself download again",
        relocate="set GRADLE_USER_HOME to another drive",
    ),
    _r(
        "win.maven-cache",
        "Maven repository",
        "rebuild",
        _U + r"\.m2\repository",
        "downloaded Maven artifacts",
        "artifacts download again",
        relocate="set localRepository in settings.xml",
    ),
    _r(
        "win.cargo-cache",
        "Cargo registry cache",
        "rebuild",
        ["{CARGOHOME}" + r"\registry", "{CARGOHOME}" + r"\git"],
        "downloaded Rust crates",
        "crates download again",
        relocate="set CARGO_HOME to another drive",
    ),
    _r(
        "win.go-mod-cache",
        "Go module cache",
        "rebuild",
        "{GOMODCACHE}",
        "downloaded Go modules",
        "modules download again",
        native=("go", "clean", "-modcache"),
        relocate="set GOMODCACHE to another drive",
    ),
    _r(
        "win.composer-cache",
        "Composer cache",
        "rebuild",
        _L + r"\Composer",
        "downloaded PHP packages",
        "packages download again",
        relocate="composer config --global cache-dir <drive>",
    ),
    _r(
        "win.conda-pkgs",
        "Conda package cache",
        "rebuild",
        [_U + r"\.conda\pkgs", _U + r"\miniconda3\pkgs", _U + r"\anaconda3\pkgs"],
        "downloaded conda packages",
        "packages download again; run 'conda clean --all --dry-run --json' first",
        relocate="set pkgs_dirs in .condarc",
    ),
    _r(
        "win.playwright",
        "Playwright browsers",
        "rebuild",
        "{PLAYWRIGHT}",
        "browsers downloaded for Playwright tests",
        "browsers download again (hundreds of MB each)",
    ),
    _r("win.cypress", "Cypress binary cache", "rebuild", "{CYPRESSCACHE}", "downloaded Cypress versions", "the binary downloads again"),
    _r("win.puppeteer", "Puppeteer browsers", "rebuild", _U + r"\.cache\puppeteer", "browsers downloaded for Puppeteer", "browsers download again"),
    _r(
        "win.hf-cache",
        "Hugging Face cache",
        "rebuild",
        "{HFCACHE}",
        "downloaded models and datasets",
        "models download again (often many GB)",
        relocate="set HF_HOME to another drive",
    ),
    _r(
        "win.torch-cache",
        "PyTorch cache",
        "rebuild",
        "{TORCHCACHE}",
        "downloaded Torch hub models",
        "models download again",
        relocate="set TORCH_HOME to another drive",
    ),
    _r(
        "win.go-build-cache",
        "Go build cache",
        "rebuild",
        "{GOCACHE}",
        "compiled Go packages",
        "the next build is slower",
        native=("go", "clean", "-cache"),
        relocate="set GOCACHE to another drive",
    ),
    _r(
        "win.mise-cache",
        "mise download cache",
        "rebuild",
        "{MISECACHE}",
        "downloaded tool archives and metadata",
        "tools download again when a version is needed",
        native=("mise", "cache", "prune"),
        relocate="set MISE_CACHE_DIR to another drive",
    ),
    _r(
        "win.winget-downloads",
        "winget installer downloads",
        "rebuild",
        [_L + r"\Temp\WinGet", "{TEMP}" + r"\WinGet"],
        "installers winget downloaded",
        "installers download again",
    ),
    _r(
        "win.choco-downloads",
        "Chocolatey downloads",
        "rebuild",
        "{TEMP}" + r"\chocolatey",
        "archives Chocolatey downloaded for installs",
        "packages download again",
    ),
    _r(
        "win.scoop-cache",
        "Scoop download cache",
        "rebuild",
        "{SCOOPHOME}" + r"\cache",
        "installers Scoop downloaded",
        "apps download again",
        native=("scoop", "cache", "rm", "*"),
    ),
    _r(
        "win.nuget-http-cache",
        "NuGet HTTP cache",
        "rebuild",
        _L + r"\NuGet\v3-cache",
        "cached package metadata responses",
        "metadata is fetched again",
        native=("dotnet", "nuget", "locals", "http-cache", "--clear"),
    ),
    _r("win.corepack-cache", "Corepack cache", "rebuild", "{COREPACKCACHE}", "downloaded Yarn and pnpm versions", "package managers download again"),
    _r("win.yarn-berry-cache", "Yarn Berry cache", "rebuild", "{YARNBERRYCACHE}", "downloaded Yarn packages", "packages download again"),
    _r("win.node-gyp-cache", "Node header downloads", "rebuild", "{NODEGYPCACHE}", "Node headers used to build native modules", "headers download again"),
    _r("win.poetry-cache", "Poetry cache", "rebuild", "{POETRYCACHE}", "downloaded artifacts and wheels Poetry built", "packages download or build again"),
    _r("win.pipx-cache", "pipx cache", "rebuild", "{PIPXCACHE}", "downloaded wheels for pipx tools", "tools download again when reinstalled"),
    _r(
        "win.deno-cache",
        "Deno cache",
        "rebuild",
        "{DENOCACHE}",
        "downloaded Deno modules and registry metadata",
        "modules download again",
        native=("deno", "clean"),
    ),
    # ---- review: the user decides ---------------------------------------------------
    _r(
        "win.recycle-bin",
        "Recycle Bin",
        "review",
        r"{DRIVE}\$Recycle.Bin",
        "files you deleted",
        "permanent; the whole bin is emptied, not single items",
        native=("powershell", "-NoProfile", "-Command", "Clear-RecycleBin -Force"),
    ),
    _r(
        "win.windows-old",
        "Previous Windows installation",
        "manual",
        r"{SYSTEMDRIVE}\Windows.old",
        "the Windows version you upgraded from",
        "you can no longer roll back to it; use the Windows tool, not file deletion",
        admin=True,
        command="Settings > System > Storage > Temporary files > Previous Windows installation(s)",
    ),
    _r(
        "win.memory-dump",
        "Kernel memory dump",
        "review",
        _W + r"\Memory.dmp",
        "full crash dump of the last blue screen",
        "the dump needed to analyse that crash is gone",
        admin=True,
    ),
    _r(
        "win.live-kernel-reports",
        "Live kernel reports",
        "review",
        _W + r"\LiveKernelReports",
        "kernel hang and hardware error reports",
        "loses diagnostics for hardware or driver hangs",
        admin=True,
    ),
    _r("win.downloads", "Downloads folder", "review", _U + r"\Downloads", "everything you downloaded", "your files; list them and choose"),
    _r(
        "win.wsl-disks",
        "WSL and Docker virtual disks",
        "review",
        [_L + r"\Packages\*\LocalState\ext4.vhdx", _L + r"\Docker\wsl\data\ext4.vhdx", _L + r"\Docker\wsl\disk\docker_data.vhdx"],
        "virtual disks of WSL distributions and Docker Desktop",
        "deleting removes the distribution or all Docker data",
        command="wsl --shutdown, then wsl --manage <distro> --set-sparse true (or --compact)",
        relocate="wsl --export / --import to another drive; Docker Desktop > Settings > Resources > Disk image location",
    ),
    _r(
        "win.ollama-models",
        "Ollama models",
        "review",
        _U + r"\.ollama\models",
        "downloaded local LLM weights",
        "models download again (many GB)",
        relocate="set OLLAMA_MODELS to another drive",
    ),
    _r("win.lm-studio-models", "LM Studio models", "review", _U + r"\.lmstudio\models", "downloaded local LLM weights", "models download again (many GB)"),
    _r(
        "win.rustup",
        "Rust toolchains",
        "review",
        "{RUSTUPHOME}",
        "installed Rust compilers and targets",
        "toolchains download again; rustup itself must stay",
        relocate="set RUSTUP_HOME to another drive",
    ),
    _r(
        "win.mise-tools",
        "mise tool installations",
        "review",
        "{MISEDATA}",
        "language runtimes installed by mise",
        "runtimes download again on next use",
    ),
    _r(
        "win.pub-cache",
        "Dart package cache",
        "review",
        _L + r"\Pub\Cache",
        "downloaded Dart and Flutter packages",
        "packages download again; global packages must be re-activated",
    ),
    _r(
        "win.android-avd",
        "Android emulators",
        "review",
        _U + r"\.android\avd",
        "emulator images with installed apps and snapshots",
        "snapshots and app data are gone",
    ),
    _r(
        "win.android-sdk",
        "Android SDK",
        "review",
        _L + r"\Android\Sdk",
        "SDK platforms, build tools and NDKs",
        "components download again; check which NDK the projects need",
    ),
    _r(
        "win.vs-shared",
        "Visual Studio shared data",
        "review",
        _L + r"\Microsoft\VisualStudio",
        "extensions and components shared by Visual Studio installations",
        "components download again; Visual Studio may repair",
    ),
    _r(
        "win.vs-installer-cache",
        "Visual Studio installer cache",
        "review",
        _P + r"\Microsoft\VisualStudio\Packages",
        "packages the Visual Studio installer uses for repair and updates",
        "repair or modify may need to download again",
    ),
    # ---- manual: the owning tool removes it ----------------------------------------
    _r(
        "win.search-index",
        "Search index",
        "manual",
        _P + r"\Microsoft\Search\Data",
        "Windows Search index",
        "rebuilt on demand; removing it only helps temporarily",
        admin=True,
        command="Indexing Options > Advanced > Rebuild",
        measure=False,
    ),
    _r(
        "win.installed-apps",
        "Installed applications",
        "manual",
        ["{PROGRAMFILES}", "{PROGRAMFILES_X86}"],
        "installed programs (see debloat.py for the inventory)",
        "uninstall through the vendor uninstaller; never delete the folder",
        admin=True,
        command="Settings > Apps > Installed apps, or the vendor uninstaller",
        measure=False,
    ),
    _r(
        "win.store-app-data",
        "Store app data folders",
        "manual",
        _L + r"\Packages\*\LocalCache",
        "cache and data of Store apps; can hold logins and sessions",
        "review app by app: delete only pure cache folders while the app is closed",
        command="inspect the app's LocalCache folder; never delete it wholesale",
    ),
    # ---- system: elevated, supported tool only --------------------------------------
    _r(
        "win.hiberfil",
        "Hibernation file",
        "system",
        r"{SYSTEMDRIVE}\hiberfil.sys",
        "disk space reserved for hibernation",
        "no hibernation and no Fast Startup until 'powercfg /h on'",
        admin=True,
        command="powercfg /h off",
    ),
    _r(
        "win.pagefile",
        "Page file",
        "system",
        r"{SYSTEMDRIVE}\pagefile.sys",
        "virtual memory",
        "less virtual memory; change it in System Properties, not by deleting the file",
        admin=True,
        command="System Properties > Advanced > Performance > Advanced > Virtual memory",
    ),
    _r(
        "win.component-store",
        "Windows component store",
        "system",
        _W + r"\WinSxS",
        "superseded component versions",
        "never delete files here; DISM removes only what is safe",
        admin=True,
        measure=False,
        command="Dism /Online /Cleanup-Image /AnalyzeComponentStore, then Dism /Online /Cleanup-Image /StartComponentCleanup",
    ),
    _r(
        "win.shadow-copies",
        "System Restore shadow copies",
        "system",
        r"{SYSTEMDRIVE}\System Volume Information",
        "restore points and file history snapshots",
        "restore points are gone; they can also hold deleted files",
        admin=True,
        measure=False,
        command="vssadmin list shadowstorage (review), then vssadmin delete shadows /for=C: /oldest",
    ),
    _r(
        "win.old-drivers",
        "Old driver packages",
        "system",
        _W + r"\System32\DriverStore",
        "driver versions kept for rollback",
        "removing the wrong package breaks a device",
        admin=True,
        measure=False,
        command="pnputil /enum-drivers (review), then pnputil /delete-driver <oemNN.inf>",
    ),
)

_H = "{HOME}"

LINUX_RULES: tuple[Rule, ...] = (
    _r("lin.go-build-cache", "Go build cache", "rebuild", "{GOCACHE}", "compiled Go packages", "the next build is slower", native=("go", "clean", "-cache")),
    _r(
        "lin.mise-cache",
        "mise download cache",
        "rebuild",
        "{MISECACHE}",
        "downloaded tool archives and metadata",
        "tools download again when a version is needed",
        native=("mise", "cache", "prune"),
    ),
    _r("lin.corepack-cache", "Corepack cache", "rebuild", "{COREPACKCACHE}", "downloaded Yarn and pnpm versions", "package managers download again"),
    _r("lin.yarn-berry-cache", "Yarn Berry cache", "rebuild", "{YARNBERRYCACHE}", "downloaded Yarn packages", "packages download again"),
    _r("lin.node-gyp-cache", "Node header downloads", "rebuild", "{NODEGYPCACHE}", "Node headers used to build native modules", "headers download again"),
    _r("lin.poetry-cache", "Poetry cache", "rebuild", "{POETRYCACHE}", "downloaded artifacts and wheels Poetry built", "packages download or build again"),
    _r("lin.pipx-cache", "pipx cache", "rebuild", "{PIPXCACHE}", "downloaded wheels for pipx tools", "tools download again when reinstalled"),
    _r(
        "lin.deno-cache",
        "Deno cache",
        "rebuild",
        "{DENOCACHE}",
        "downloaded Deno modules and registry metadata",
        "modules download again",
        native=("deno", "clean"),
    ),
    _r(
        "lin.user-tmp",
        "Temporary files",
        "safe",
        "/tmp",
        "temporary files of all users",
        "none for files untouched since the last boot; running programs may still use /tmp",
        admin=True,
        since_boot=True,
    ),
    _r(
        "lin.var-tmp",
        "Persistent temporary files",
        "safe",
        "/var/tmp",
        "temporary files kept across reboots",
        "old leftovers only; some installers keep state here",
        admin=True,
    ),
    _r("lin.thumbnails", "Thumbnail cache", "safe", _H + "/.cache/thumbnails", "image thumbnails", "thumbnails are generated again"),
    _r(
        "lin.var-log",
        "System logs",
        "safe",
        "/var/log",
        "system and service logs outside the journal",
        "loses log history; keep while troubleshooting",
        admin=True,
    ),
    _r(
        "lin.journal",
        "systemd journal",
        "safe",
        "/var/log/journal",
        "structured system journal",
        "loses log history",
        admin=True,
        native=("journalctl", "--vacuum-time=30d"),
    ),
    _r("lin.var-crash", "Crash reports", "safe", "/var/crash", "crash dumps of system packages", "loses crash diagnostics", admin=True),
    _r("lin.coredumps", "Core dumps", "safe", "/var/lib/systemd/coredump", "core dumps collected by systemd", "loses crash diagnostics", admin=True),
    _r(
        "lin.browser-cache",
        "Browser caches",
        "rebuild",
        [
            _H + "/.cache/google-chrome",
            _H + "/.cache/chromium",
            _H + "/.cache/mozilla",
            _H + "/.cache/BraveSoftware",
            _H + "/.cache/opera",
            _H + "/.cache/vivaldi",
            _H + "/.cache/microsoft-edge",
        ],
        "browser caches",
        "sites load slower once; logins stay",
        guards=("chrome", "chromium", "firefox", "brave", "opera", "vivaldi", "msedge"),
    ),
    _r(
        "lin.chrome-ai-model",
        "Chrome on-device model",
        "rebuild",
        _H + "/.config/google-chrome/OptGuideOnDeviceModel",
        "the multi-GB AI model Chrome downloads for on-device features",
        "Chrome downloads it again unless the flag is disabled",
        guards=("chrome",),
    ),
    _r(
        "lin.electron-cache",
        "Chat and editor caches",
        "rebuild",
        [
            _H + "/.config/discord/Cache",
            _H + "/.config/discord/Code Cache",
            _H + "/.config/discord/GPUCache",
            _H + "/.config/Code/CachedData",
            _H + "/.config/Code/Cache",
            _H + "/.config/Code/Code Cache",
            _H + "/.config/Code/GPUCache",
            _H + "/.config/Slack/Cache",
            _H + "/.config/Slack/Code Cache",
            _H + "/.config/Slack/GPUCache",
        ],
        "caches of Discord, VS Code and Slack",
        "content loads again",
        guards=("discord", "code", "slack"),
    ),
    _r(
        "lin.apt-cache",
        "APT package cache",
        "rebuild",
        "/var/cache/apt/archives",
        "downloaded .deb packages",
        "packages download again",
        admin=True,
        native=("apt-get", "clean"),
    ),
    _r(
        "lin.dnf-cache",
        "DNF cache",
        "rebuild",
        "/var/cache/dnf",
        "downloaded RPM packages and metadata",
        "packages download again",
        admin=True,
        native=("dnf", "clean", "all"),
    ),
    _r(
        "lin.pacman-cache",
        "Pacman package cache",
        "rebuild",
        "/var/cache/pacman/pkg",
        "downloaded packages",
        "packages not installed any more are removed from the cache",
        admin=True,
        native=("pacman", "-Sc", "--noconfirm"),
    ),
    _r(
        "lin.flatpak",
        "Unused Flatpak runtimes",
        "rebuild",
        [_H + "/.local/share/flatpak", "/var/lib/flatpak"],
        "Flatpak applications and runtimes",
        "unused runtimes are removed; hard links mean deleting folders frees nothing",
        native=("flatpak", "uninstall", "--unused", "--assumeyes"),
    ),
    _r(
        "lin.pip-cache",
        "pip cache",
        "rebuild",
        "{PIPCACHE}",
        "downloaded Python wheels",
        "packages download again",
        native=("{PYTHON}", "-m", "pip", "cache", "purge"),
        relocate="set PIP_CACHE_DIR to another volume",
    ),
    _r(
        "lin.uv-cache",
        "uv cache",
        "rebuild",
        "{UVCACHE}",
        "downloaded Python packages and interpreters",
        "packages download again",
        native=("uv", "cache", "prune"),
        relocate="set UV_CACHE_DIR to another volume",
    ),
    _r(
        "lin.npm-cache",
        "npm cache",
        "rebuild",
        "{NPMCACHE}" + "/_cacache",
        "downloaded npm packages",
        "packages download again",
        native=("npm", "cache", "verify"),
        relocate="npm config set cache <volume>/npm",
    ),
    _r(
        "lin.npx-cache",
        "npx temporary packages",
        "rebuild",
        "{NPMCACHE}" + "/_npx",
        "one-off execution environments created by npx",
        "npx downloads them again",
    ),
    _r(
        "lin.pnpm-store",
        "pnpm store",
        "rebuild",
        [_H + "/.local/share/pnpm/store", _H + "/.pnpm-store"],
        "content-addressed package store",
        "packages download again",
        native=("pnpm", "store", "prune"),
        relocate="pnpm config set store-dir <volume>/pnpm",
    ),
    _r("lin.yarn-cache", "Yarn cache", "rebuild", _H + "/.cache/yarn", "downloaded Yarn packages", "packages download again"),
    _r("lin.bun-cache", "Bun cache", "rebuild", "{BUNCACHE}", "downloaded Bun packages", "packages download again"),
    _r(
        "lin.go-mod-cache",
        "Go module cache",
        "rebuild",
        "{GOMODCACHE}",
        "downloaded Go modules",
        "modules download again",
        native=("go", "clean", "-modcache"),
        relocate="set GOMODCACHE to another volume",
    ),
    _r(
        "lin.cargo-cache",
        "Cargo registry cache",
        "rebuild",
        ["{CARGOHOME}" + "/registry", "{CARGOHOME}" + "/git"],
        "downloaded Rust crates",
        "crates download again",
        relocate="set CARGO_HOME to another volume",
    ),
    _r(
        "lin.gradle-cache",
        "Gradle caches",
        "rebuild",
        ["{GRADLEHOME}" + "/caches", "{GRADLEHOME}" + "/wrapper/dists"],
        "Gradle build caches and downloaded distributions",
        "dependencies and Gradle itself download again",
        relocate="set GRADLE_USER_HOME to another volume",
    ),
    _r("lin.maven-cache", "Maven repository", "rebuild", _H + "/.m2/repository", "downloaded Maven artifacts", "artifacts download again"),
    _r("lin.composer-cache", "Composer cache", "rebuild", _H + "/.cache/composer", "downloaded PHP packages", "packages download again"),
    _r(
        "lin.conda-pkgs",
        "Conda package cache",
        "rebuild",
        [_H + "/.conda/pkgs", _H + "/miniconda3/pkgs", _H + "/anaconda3/pkgs"],
        "downloaded conda packages",
        "packages download again; run 'conda clean --all --dry-run --json' first",
    ),
    _r("lin.playwright", "Playwright browsers", "rebuild", "{PLAYWRIGHT}", "browsers downloaded for Playwright tests", "browsers download again"),
    _r("lin.cypress", "Cypress binary cache", "rebuild", "{CYPRESSCACHE}", "downloaded Cypress versions", "the binary downloads again"),
    _r("lin.puppeteer", "Puppeteer browsers", "rebuild", _H + "/.cache/puppeteer", "browsers downloaded for Puppeteer", "browsers download again"),
    _r(
        "lin.hf-cache",
        "Hugging Face cache",
        "rebuild",
        "{HFCACHE}",
        "downloaded models and datasets",
        "models download again (often many GB)",
        relocate="set HF_HOME to another volume",
    ),
    _r(
        "lin.torch-cache",
        "PyTorch cache",
        "rebuild",
        "{TORCHCACHE}",
        "downloaded Torch hub models",
        "models download again",
        relocate="set TORCH_HOME to another volume",
    ),
    _r(
        "lin.dart-cache",
        "Dart analyzer cache",
        "rebuild",
        _H + "/.dartServer/.analysis-driver",
        "Dart analysis cache that grows without bound",
        "rebuilt by the analyzer",
    ),
    _r("lin.trash", "Trash", "review", _H + "/.local/share/Trash", "files you deleted", "permanent"),
    _r("lin.downloads", "Downloads folder", "review", _H + "/Downloads", "everything you downloaded", "your files; list them and choose"),
    _r(
        "lin.ollama-models",
        "Ollama models",
        "review",
        _H + "/.ollama/models",
        "downloaded local LLM weights",
        "models download again (many GB)",
        relocate="set OLLAMA_MODELS to another volume",
    ),
    _r("lin.lm-studio-models", "LM Studio models", "review", _H + "/.lmstudio/models", "downloaded local LLM weights", "models download again (many GB)"),
    _r(
        "lin.rustup",
        "Rust toolchains",
        "review",
        "{RUSTUPHOME}",
        "installed Rust compilers and targets",
        "toolchains download again",
        relocate="set RUSTUP_HOME to another volume",
    ),
    _r("lin.pyenv", "pyenv versions", "review", _H + "/.pyenv", "Python interpreters installed by pyenv", "interpreters download again"),
    _r(
        "lin.nvm",
        "nvm Node versions",
        "review",
        _H + "/.nvm",
        "Node.js versions installed by nvm",
        "versions download again; its lib/node_modules holds npm itself",
    ),
    _r("lin.sdkman", "SDKMAN candidates", "review", _H + "/.sdkman", "Java and JVM tools installed by SDKMAN", "candidates download again"),
    _r(
        "lin.android-avd",
        "Android emulators",
        "review",
        _H + "/.android/avd",
        "emulator images with installed apps and snapshots",
        "snapshots and app data are gone",
    ),
    _r(
        "lin.android-sdk",
        "Android SDK",
        "review",
        [_H + "/Android/Sdk", "/usr/lib/android-sdk"],
        "SDK platforms, build tools and NDKs",
        "components download again; check which NDK the projects need",
        admin=True,
    ),
    _r("lin.virtualbox", "VirtualBox machines", "review", _H + "/VirtualBox VMs", "virtual machine disks", "the machines are gone"),
    _r("lin.vagrant", "Vagrant boxes", "review", _H + "/.vagrant.d", "downloaded Vagrant boxes", "boxes download again"),
    _r("lin.libvirt-images", "libvirt images", "review", "/var/lib/libvirt/images", "virtual machine disks", "the machines are gone", admin=True),
    _r(
        "lin.snap-old",
        "Old snap revisions",
        "manual",
        "/var/lib/snapd/snaps",
        "previous revisions of snap packages",
        "removed one by one with 'snap remove <name> --revision <n>'",
        admin=True,
        command="snap list --all, then snap remove <name> --revision <n>",
    ),
    _r(
        "lin.docker",
        "Docker data",
        "manual",
        ["/var/lib/docker", "/var/lib/containers", _H + "/.local/share/containers"],
        "container images, layers and volumes",
        "prune only what you approve; volumes can hold real data",
        admin=True,
        command="docker system df, then docker system prune (add --volumes only with approval)",
    ),
    _r(
        "lin.steam",
        "Steam library",
        "manual",
        [_H + "/.local/share/Steam", _H + "/snap/steam/common/.local/share/Steam"],
        "installed games and Proton runtimes",
        "games download again; compatdata can hold saves",
        admin=True,
        command="uninstall in Steam; never delete steamapps by hand",
    ),
    _r(
        "lin.timeshift",
        "Timeshift snapshots",
        "manual",
        "/timeshift",
        "system restore snapshots",
        "restore points are gone",
        admin=True,
        command="delete snapshots in the Timeshift application",
    ),
    _r(
        "lin.old-kernels",
        "Old kernels",
        "manual",
        "/boot",
        "kernels and initramfs images of earlier versions",
        "keep the running kernel and one fallback",
        admin=True,
        command="uname -r; dpkg -l 'linux-image-*' (or rpm -q kernel), then remove the old ones with the package manager",
    ),
)

MACOS_RULES: tuple[Rule, ...] = (
    _r("mac.go-build-cache", "Go build cache", "rebuild", "{GOCACHE}", "compiled Go packages", "the next build is slower", native=("go", "clean", "-cache")),
    _r(
        "mac.mise-cache",
        "mise download cache",
        "rebuild",
        "{MISECACHE}",
        "downloaded tool archives and metadata",
        "tools download again when a version is needed",
        native=("mise", "cache", "prune"),
    ),
    _r("mac.corepack-cache", "Corepack cache", "rebuild", "{COREPACKCACHE}", "downloaded Yarn and pnpm versions", "package managers download again"),
    _r("mac.yarn-berry-cache", "Yarn Berry cache", "rebuild", "{YARNBERRYCACHE}", "downloaded Yarn packages", "packages download again"),
    _r("mac.node-gyp-cache", "Node header downloads", "rebuild", "{NODEGYPCACHE}", "Node headers used to build native modules", "headers download again"),
    _r("mac.poetry-cache", "Poetry cache", "rebuild", "{POETRYCACHE}", "downloaded artifacts and wheels Poetry built", "packages download or build again"),
    _r("mac.pipx-cache", "pipx cache", "rebuild", "{PIPXCACHE}", "downloaded wheels for pipx tools", "tools download again when reinstalled"),
    _r(
        "mac.deno-cache",
        "Deno cache",
        "rebuild",
        "{DENOCACHE}",
        "downloaded Deno modules and registry metadata",
        "modules download again",
        native=("deno", "clean"),
    ),
    _r("mac.user-caches", "User caches", "safe", _H + "/Library/Caches", "caches of your applications", "apps refill them; close the apps you use first"),
    _r("mac.system-caches", "System caches", "safe", "/Library/Caches", "caches shared by all users", "apps refill them", admin=True),
    _r("mac.user-logs", "User logs", "safe", _H + "/Library/Logs", "application logs", "loses log history; keep while troubleshooting"),
    _r(
        "mac.system-logs",
        "System logs",
        "safe",
        ["/Library/Logs", "/private/var/log"],
        "system and service logs",
        "loses log history; keep while troubleshooting",
        admin=True,
    ),
    _r(
        "mac.temp",
        "Temporary files",
        "safe",
        "/private/var/folders",
        "per-user temporary files",
        "none for files untouched since the last boot",
        admin=True,
        since_boot=True,
    ),
    _r(
        "mac.xcode-derived-data",
        "Xcode DerivedData",
        "rebuild",
        _H + "/Library/Developer/Xcode/DerivedData",
        "intermediate build products and indexes of Xcode",
        "the next build recreates them; first build is slower",
    ),
    _r(
        "mac.xcode-device-support",
        "Xcode device support",
        "rebuild",
        _H + "/Library/Developer/Xcode/iOS DeviceSupport",
        "symbols copied from connected devices",
        "symbols copy again when a device is connected",
    ),
    _r(
        "mac.homebrew-cache",
        "Homebrew cache",
        "rebuild",
        [_H + "/Library/Caches/Homebrew", "/Library/Caches/Homebrew"],
        "downloaded bottles and stale versions",
        "formulae download again",
        native=("brew", "cleanup", "-s", "--prune=all"),
    ),
    _r(
        "mac.browser-cache",
        "Browser caches",
        "rebuild",
        [_H + "/Library/Caches/Google/Chrome", _H + "/Library/Caches/Firefox", _H + "/Library/Caches/BraveSoftware", _H + "/Library/Caches/com.apple.Safari"],
        "browser caches",
        "sites load slower once; logins stay",
        guards=("Google Chrome", "firefox", "Brave Browser", "Safari"),
    ),
    _r(
        "mac.electron-cache",
        "Chat and editor caches",
        "rebuild",
        [
            _H + "/Library/Application Support/discord/Cache",
            _H + "/Library/Application Support/discord/Code Cache",
            _H + "/Library/Application Support/discord/GPUCache",
            _H + "/Library/Application Support/Code/CachedData",
            _H + "/Library/Application Support/Code/Cache",
            _H + "/Library/Application Support/Code/Code Cache",
            _H + "/Library/Application Support/Code/GPUCache",
            _H + "/Library/Application Support/Slack/Cache",
            _H + "/Library/Application Support/Slack/Code Cache",
            _H + "/Library/Application Support/Slack/GPUCache",
        ],
        "caches of Discord, VS Code and Slack",
        "content loads again",
        guards=("Discord", "Code", "Slack"),
    ),
    _r(
        "mac.container-caches",
        "Sandboxed app caches",
        "rebuild",
        _H + "/Library/Containers/*/Data/Library/Caches",
        "cache folders inside app containers",
        "apps refill them",
    ),
    _r(
        "mac.simulator-devices",
        "Unavailable simulator devices",
        "rebuild",
        _H + "/Library/Developer/CoreSimulator/Devices",
        "simulator devices whose runtime is gone",
        "devices are recreated when needed",
        native=("xcrun", "simctl", "delete", "unavailable"),
    ),
    _r(
        "mac.pip-cache",
        "pip cache",
        "rebuild",
        "{PIPCACHE}",
        "downloaded Python wheels",
        "packages download again",
        native=("{PYTHON}", "-m", "pip", "cache", "purge"),
        relocate="set PIP_CACHE_DIR to another volume",
    ),
    _r(
        "mac.uv-cache",
        "uv cache",
        "rebuild",
        "{UVCACHE}",
        "downloaded Python packages and interpreters",
        "packages download again",
        native=("uv", "cache", "prune"),
        relocate="set UV_CACHE_DIR to another volume",
    ),
    _r(
        "mac.npm-cache",
        "npm cache",
        "rebuild",
        ["{NPMCACHE}" + "/_cacache", "{NPMCACHE}" + "/_npx"],
        "downloaded npm packages and npx environments",
        "packages download again",
        native=("npm", "cache", "verify"),
        relocate="npm config set cache <volume>/npm",
    ),
    _r(
        "mac.pnpm-store",
        "pnpm store",
        "rebuild",
        _H + "/Library/pnpm/store",
        "content-addressed package store",
        "packages download again",
        native=("pnpm", "store", "prune"),
        relocate="pnpm config set store-dir <volume>/pnpm",
    ),
    _r("mac.yarn-cache", "Yarn cache", "rebuild", _H + "/Library/Caches/yarn", "downloaded Yarn packages", "packages download again"),
    _r("mac.bun-cache", "Bun cache", "rebuild", "{BUNCACHE}", "downloaded Bun packages", "packages download again"),
    _r(
        "mac.go-mod-cache",
        "Go module cache",
        "rebuild",
        "{GOMODCACHE}",
        "downloaded Go modules",
        "modules download again",
        native=("go", "clean", "-modcache"),
        relocate="set GOMODCACHE to another volume",
    ),
    _r(
        "mac.cargo-cache",
        "Cargo registry cache",
        "rebuild",
        ["{CARGOHOME}" + "/registry", "{CARGOHOME}" + "/git"],
        "downloaded Rust crates",
        "crates download again",
        relocate="set CARGO_HOME to another volume",
    ),
    _r(
        "mac.gradle-cache",
        "Gradle caches",
        "rebuild",
        ["{GRADLEHOME}" + "/caches", "{GRADLEHOME}" + "/wrapper/dists"],
        "Gradle build caches and downloaded distributions",
        "dependencies and Gradle itself download again",
        relocate="set GRADLE_USER_HOME to another volume",
    ),
    _r("mac.maven-cache", "Maven repository", "rebuild", _H + "/.m2/repository", "downloaded Maven artifacts", "artifacts download again"),
    _r(
        "mac.hf-cache",
        "Hugging Face cache",
        "rebuild",
        "{HFCACHE}",
        "downloaded models and datasets",
        "models download again (often many GB)",
        relocate="set HF_HOME to another volume",
    ),
    _r(
        "mac.torch-cache",
        "PyTorch cache",
        "rebuild",
        "{TORCHCACHE}",
        "downloaded Torch hub models",
        "models download again",
        relocate="set TORCH_HOME to another volume",
    ),
    _r(
        "mac.playwright",
        "Playwright browsers",
        "rebuild",
        "{PLAYWRIGHT}",
        "browsers downloaded for Playwright tests",
        "browsers download again",
    ),
    _r("mac.cypress", "Cypress binary cache", "rebuild", "{CYPRESSCACHE}", "downloaded Cypress versions", "the binary downloads again"),
    _r("mac.trash", "Trash", "review", _H + "/.Trash", "files you deleted", "permanent"),
    _r("mac.downloads", "Downloads folder", "review", _H + "/Downloads", "everything you downloaded", "your files; list them and choose"),
    _r(
        "mac.simulator-runtimes",
        "Simulator runtimes",
        "review",
        ["/Library/Developer/CoreSimulator", _H + "/Library/Developer/CoreSimulator"],
        "iOS, watchOS and tvOS simulator runtimes (often 10+ GB each)",
        "runtimes download again when needed",
        admin=True,
        command="xcrun simctl runtime list, then xcrun simctl runtime delete <UUID>",
    ),
    _r(
        "mac.xcode-archives",
        "Xcode archives",
        "review",
        _H + "/Library/Developer/Xcode/Archives",
        "archived builds of your apps",
        "shipped builds and their dSYMs are gone",
    ),
    _r(
        "mac.ios-backups",
        "iPhone and iPad backups",
        "review",
        _H + "/Library/Application Support/MobileSync/Backup",
        "local device backups made by Finder",
        "the only local copy of a device backup is gone",
    ),
    _r("mac.orbstack", "OrbStack data", "review", _H + "/.orbstack", "containers, volumes and Linux machines of OrbStack", "machines and volumes are gone"),
    _r("mac.parallels", "Parallels machines", "review", _H + "/Parallels", "virtual machine disks", "the machines are gone"),
    _r("mac.utm", "UTM machines", "review", _H + "/Library/Containers/com.utmapp.UTM", "virtual machine disks", "the machines are gone"),
    _r(
        "mac.ollama-models",
        "Ollama models",
        "review",
        _H + "/.ollama/models",
        "downloaded local LLM weights",
        "models download again (many GB)",
        relocate="set OLLAMA_MODELS to another volume",
    ),
    _r("mac.lm-studio-models", "LM Studio models", "review", _H + "/.lmstudio/models", "downloaded local LLM weights", "models download again (many GB)"),
    _r(
        "mac.rustup",
        "Rust toolchains",
        "review",
        "{RUSTUPHOME}",
        "installed Rust compilers and targets",
        "toolchains download again",
        relocate="set RUSTUP_HOME to another volume",
    ),
    _r(
        "mac.android-avd",
        "Android emulators",
        "review",
        _H + "/.android/avd",
        "emulator images with installed apps and snapshots",
        "snapshots and app data are gone",
    ),
    _r("mac.android-sdk", "Android SDK", "review", _H + "/Library/Android/sdk", "SDK platforms, build tools and NDKs", "components download again"),
    _r(
        "mac.docker",
        "Docker Desktop data",
        "manual",
        _H + "/Library/Containers/com.docker.docker/Data",
        "container images, layers and volumes",
        "purge only what you approve; volumes can hold real data",
        command="docker system df, then Docker Desktop > Troubleshoot > Clean",
    ),
    _r(
        "mac.steam",
        "Steam library",
        "manual",
        _H + "/Library/Application Support/Steam",
        "installed games",
        "games download again",
        command="uninstall in Steam",
    ),
    _r(
        "mac.local-snapshots",
        "APFS local snapshots",
        "system",
        "/",
        "Time Machine local snapshots that hold deleted files",
        "local restore points are gone",
        admin=True,
        measure=False,
        command="tmutil listlocalsnapshots /, then sudo tmutil deletelocalsnapshots <date>",
    ),
)

ARTIFACT_RULES: tuple[ArtifactRule, ...] = (
    ArtifactRule(
        "dev.node-modules",
        "Node dependencies",
        ("node_modules",),
        "rebuild",
        "downloaded JavaScript dependencies of one project",
        "reinstalled from the lockfile; needs the network",
        rebuild="npm ci (or pnpm install --frozen-lockfile / yarn install --frozen-lockfile)",
        manifests=("package.json",),
        guards=("node.exe", "node", "bun.exe", "bun", "deno.exe", "deno"),
    ),
    ArtifactRule(
        "dev.python-venv",
        "Python virtual environments",
        (".venv", "venv"),
        "rebuild",
        "per-project Python environment",
        "recreated from the project manifest",
        rebuild="uv sync, or python -m venv .venv && pip install -r requirements.txt",
        manifests=("pyproject.toml", "requirements.txt", "uv.lock", "poetry.lock", "Pipfile.lock", "Pipfile"),
        guards=("python.exe", "python", "python3", "uv.exe", "uv"),
    ),
    ArtifactRule(
        "dev.rust-target",
        "Rust build output",
        ("target",),
        "review",
        "compiled Rust crates of one project",
        "cargo rebuilds target/debug; target/release can hold your final binaries",
        rebuild="cargo build (debug) / cargo build --release",
        manifests=("Cargo.toml",),
        tier_without_manifest="review",
        guards=("cargo.exe", "cargo", "rustc.exe", "rustc"),
    ),
    ArtifactRule(
        "dev.build-output",
        "Build output folders",
        (
            "build",
            "dist",
            "out",
            "release",
            "artifacts",
            ".next",
            ".nuxt",
            ".turbo",
            ".output",
            ".parcel-cache",
            ".vite",
            ".svelte-kit",
            "coverage",
            ".gradle",
            ".vs",
            "Pods",
            ".dart_tool",
            "DerivedData",
            "zig-cache",
            ".zig-cache",
            "cmake-build-*",
        ),
        "review",
        "generated output of a project",
        "may contain releases, installers or deliverables; rebuildable only if you know the project",
        rebuild="the project's own build command",
    ),
    ArtifactRule(
        "dev.pycache",
        "Interpreter and tool caches",
        ("__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".nox", ".ipynb_checkpoints", ".hypothesis"),
        "safe",
        "caches that interpreters and tools recreate",
        "none",
    ),
)

_BY_OS = {"windows": WINDOWS_RULES, "linux": LINUX_RULES, "macos": MACOS_RULES}


def rules_for(os_name: str) -> tuple[Rule, ...]:
    """Rules that apply to `os_name` (`"windows"`, `"linux"`, `"macos"`)."""
    return _BY_OS.get(os_name, ())


def rule_by_id(rule_id: str) -> Rule | None:
    """Look up a rule in every platform catalogue."""
    for rules in _BY_OS.values():
        for rule in rules:
            if rule.id == rule_id:
                return rule
    return None


def artifact_by_id(rule_id: str) -> ArtifactRule | None:
    """Look up an artifact rule."""
    return next((rule for rule in ARTIFACT_RULES if rule.id == rule_id), None)


def artifact_for_name(name: str) -> ArtifactRule | None:
    """Artifact rule whose names match a directory name (`*` = prefix)."""
    lowered = name.lower()
    for rule in ARTIFACT_RULES:
        for pattern in rule.names:
            if pattern.endswith("*"):
                if lowered.startswith(pattern[:-1]):
                    return rule
            elif lowered == pattern:
                return rule
    return None


def manifest_present(rule: ArtifactRule, parent: str) -> bool:
    """True when a file that proves rebuildability sits next to the directory."""
    if not rule.manifests:
        return True
    if rule.id == "dev.node-modules":
        locks = ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock", "bun.lockb", "npm-shrinkwrap.json")
        has_lock = any(os.path.isfile(os.path.join(parent, lock)) for lock in locks)
        return os.path.isfile(os.path.join(parent, "package.json")) and has_lock
    return any(os.path.isfile(os.path.join(parent, name)) for name in rule.manifests)


def _env(*names: str) -> str:
    """First set environment variable among ``names`` (case-insensitive), or ``""``."""
    for name in names:
        for key, value in os.environ.items():
            if key.lower() == name.lower() and value:
                return value
    return ""


def env_map() -> dict[str, str]:
    """Values for the path templates of the current host.

    Cache locations follow the environment variable of their tool, so a cache
    that was moved to another drive (``UV_CACHE_DIR``, ``PIP_CACHE_DIR``, ...) is
    still found; without the variable the documented default is used.
    """
    home = os.path.expanduser("~")
    windows = sys.platform == "win32"
    linux = sys.platform.startswith("linux")
    xdg_cache = _env("XDG_CACHE_HOME") or os.path.join(home, ".cache")
    xdg_data = _env("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
    if windows:
        local = os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
        base = {
            "HOME": home,
            "USERPROFILE": os.environ.get("USERPROFILE", home),
            "LOCALAPPDATA": local,
            "APPDATA": os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming"),
            "LOCALLOW": os.path.join(home, "AppData", "LocalLow"),
            "TEMP": os.environ.get("TEMP") or os.path.join(local, "Temp"),
            "SYSTEMDRIVE": os.environ.get("SystemDrive", "C:"),
            "WINDIR": os.environ.get("windir", r"C:\Windows"),
            "PROGRAMDATA": os.environ.get("ProgramData", r"C:\ProgramData"),
            "PROGRAMFILES": os.environ.get("ProgramFiles", r"C:\Program Files"),
            "PROGRAMFILES_X86": os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        }
    else:
        base = {"HOME": home, "TEMP": os.environ.get("TMPDIR", "/tmp")}
    tool_cache = xdg_cache if linux else os.path.join(home, "Library", "Caches")
    return {
        **base,
        "XDG_CACHE": xdg_cache,
        "XDG_DATA": xdg_data,
        "UVCACHE": _env("UV_CACHE_DIR") or (os.path.join(local, "uv", "cache") if windows else os.path.join(tool_cache, "uv")),
        "PIPCACHE": _env("PIP_CACHE_DIR") or (os.path.join(local, "pip", "cache") if windows else os.path.join(tool_cache, "pip")),
        "NPMCACHE": _env("npm_config_cache", "NPM_CONFIG_CACHE") or (os.path.join(local, "npm-cache") if windows else os.path.join(home, ".npm")),
        "BUNCACHE": _env("BUN_INSTALL_CACHE_DIR") or os.path.join(_env("BUN_INSTALL") or os.path.join(home, ".bun"), "install", "cache"),
        "GOMODCACHE": _env("GOMODCACHE") or os.path.join(_env("GOPATH") or os.path.join(home, "go"), "pkg", "mod"),
        "GOCACHE": _env("GOCACHE") or (os.path.join(local, "go-build") if windows else os.path.join(tool_cache, "go-build")),
        "NUGETPACKAGES": _env("NUGET_PACKAGES") or os.path.join(home, ".nuget", "packages"),
        "GRADLEHOME": _env("GRADLE_USER_HOME") or os.path.join(home, ".gradle"),
        "CARGOHOME": _env("CARGO_HOME") or os.path.join(home, ".cargo"),
        "RUSTUPHOME": _env("RUSTUP_HOME") or os.path.join(home, ".rustup"),
        "PLAYWRIGHT": _env("PLAYWRIGHT_BROWSERS_PATH") or (os.path.join(local, "ms-playwright") if windows else os.path.join(tool_cache, "ms-playwright")),
        "CYPRESSCACHE": _env("CYPRESS_CACHE_FOLDER") or (os.path.join(local, "Cypress", "Cache") if windows else os.path.join(tool_cache, "Cypress")),
        "HFCACHE": _env("HF_HOME") or os.path.join(xdg_cache, "huggingface"),
        "TORCHCACHE": _env("TORCH_HOME") or os.path.join(xdg_cache, "torch"),
        "MISECACHE": _env("MISE_CACHE_DIR") or (os.path.join(local, "mise", "cache") if windows else os.path.join(xdg_cache, "mise")),
        "MISEDATA": _env("MISE_DATA_DIR") or os.path.join(home, ".local", "share", "mise"),
        "COREPACKCACHE": _env("COREPACK_HOME") or (os.path.join(local, "node", "corepack") if windows else os.path.join(xdg_cache, "node", "corepack")),
        "POETRYCACHE": _env("POETRY_CACHE_DIR") or (os.path.join(local, "pypoetry", "Cache") if windows else os.path.join(xdg_cache, "pypoetry")),
        "DENOCACHE": _env("DENO_DIR") or (os.path.join(local, "deno") if windows else os.path.join(tool_cache, "deno")),
        "SCOOPHOME": _env("SCOOP") or os.path.join(os.environ.get("USERPROFILE", home) if windows else home, "scoop"),
        "NODEGYPCACHE": os.path.join(local, "node-gyp") if windows else os.path.join(tool_cache, "node-gyp"),
        "ELECTRONCACHE": os.path.join(local, "electron", "Cache") if windows else os.path.join(tool_cache, "electron"),
        "PIPXCACHE": os.path.join(local, "pipx", "Cache") if windows else os.path.join(xdg_cache, "pipx"),
        "YARNBERRYCACHE": os.path.join(local, "Yarn", "Berry", "cache") if windows else os.path.join(home, ".yarn", "berry", "cache"),
    }


def expand(rule: Rule, drives: list[str] | None = None) -> list[str]:
    """Concrete paths of a rule on this host (globs expanded, order kept)."""
    env = env_map()
    found: list[str] = []
    for template in rule.paths:
        variants = [template]
        if "{DRIVE}" in template:
            roots = drives if drives else [env.get("SYSTEMDRIVE", "C:")]
            variants = [template.replace("{DRIVE}", root.rstrip("\\/")) for root in roots]
        for variant in variants:
            try:
                path = variant.format_map(env)
            except KeyError:
                continue
            if any(char in path for char in "*?["):
                found.extend(sorted(glob.glob(path)))
            else:
                found.append(os.path.normpath(path))
    return found


def rule_paths(rule: Rule, drives: list[str] | None = None) -> list[str]:
    """Expanded paths of a rule without duplicates.

    The key is the resolved path, so a folder reached through an 8.3 short name
    (``%TEMP%``) and through its long name (``%LOCALAPPDATA%\\Temp``) counts once.
    """
    unique: list[str] = []
    seen: set[str] = set()
    for path in expand(rule, drives):
        key = os.path.normcase(os.path.realpath(os.path.abspath(path)))
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def all_rules() -> tuple[Rule, ...]:
    """Every rule of every platform (for `--rules` and tests)."""
    return WINDOWS_RULES + LINUX_RULES + MACOS_RULES

"""Refusals that hold whatever a plan, a message or a stale scan says.

The scanner never proposes these locations, and the cleaner re-checks every
target against this module immediately before it acts. Classification here is
a pure function of the path, so a tampered or outdated plan cannot widen it.
"""

from __future__ import annotations

import os
import sys

from . import rules as catalogue

_REPARSE_POINT = 0x400

# Directory or file names that are never cleanup targets, at any depth.
PROTECTED_NAMES = frozenset(
    {
        ".git",
        ".svn",
        ".hg",
        ".ssh",
        ".gnupg",
        ".gpg",
        ".aws",
        ".kube",
        ".azure",
        ".docker",
        ".password-store",
        "keychains",
        "keychain",
        "credentials",
        "cookies",
        "login data",
        "key4.db",
        "logins.json",
        "key3.db",
        "system volume information",
        "$recycle.bin",
        "winsxs",
        "driverstore",
        "package cache",
        "service worker",
        "indexeddb",
        "local storage",
        "session storage",
        "wallet",
        "wallets",
        "id_rsa",
        "id_ed25519",
    }
)
PROTECTED_EXTENSIONS = frozenset(
    {
        ".kdbx",
        ".keychain",
        ".key",
        ".pem",
        ".ovpn",
        ".mobileconfig",
        ".ppk",
        ".pfx",
        ".p12",
    }
)
CLOUD_NAMES = frozenset({"dropbox", "google drive", "googledrive", "nextcloud", "pcloud", "box", "box sync"})

_WINDOWS_PREFIXES = (
    r"{WINDIR}\System32",
    r"{WINDIR}\SysWOW64",
    r"{WINDIR}\WinSxS",
    r"{WINDIR}\Installer",
    r"{WINDIR}\Boot",
    r"{WINDIR}\EFI",
    r"{WINDIR}\Fonts",
    r"{WINDIR}\servicing",
    r"{SYSTEMDRIVE}\Program Files",
    r"{SYSTEMDRIVE}\Program Files (x86)",
    r"{PROGRAMDATA}\Package Cache",
    r"{PROGRAMDATA}\Microsoft\Windows Defender",
    r"{SYSTEMDRIVE}\Boot",
    r"{SYSTEMDRIVE}\EFI",
    r"{SYSTEMDRIVE}\Recovery",
    r"{SYSTEMDRIVE}\System Volume Information",
    r"{SYSTEMDRIVE}\$Recycle.Bin",
    r"{USERPROFILE}\.ssh",
    r"{USERPROFILE}\.gnupg",
    r"{USERPROFILE}\.aws",
    r"{USERPROFILE}\.kube",
    r"{USERPROFILE}\.azure",
    r"{APPDATA}\Microsoft\Protect",
    r"{APPDATA}\Microsoft\Credentials",
    r"{APPDATA}\Microsoft\Crypto",
    r"{APPDATA}\Microsoft\SystemCertificates",
    r"{LOCALAPPDATA}\Microsoft\Credentials",
    r"{APPDATA}\npm\node_modules",
    r"{APPDATA}\nvm",
    r"{USERPROFILE}\.nvm",
    r"{APPDATA}\fnm",
    r"{LOCALAPPDATA}\fnm_multishells",
    r"{LOCALAPPDATA}\Volta",
    r"{LOCALAPPDATA}\pnpm\global",
)
_POSIX_PREFIXES = (
    "/bin",
    "/sbin",
    "/lib",
    "/lib32",
    "/lib64",
    "/usr",
    "/etc",
    "/dev",
    "/proc",
    "/sys",
    "/run",
    "/System",
    "/private/var/db",
    "/Library/Keychains",
    "/Library/Security",
    "/Applications",
    "{HOME}/.ssh",
    "{HOME}/.gnupg",
    "{HOME}/.aws",
    "{HOME}/.kube",
    "{HOME}/.azure",
    "{HOME}/.docker",
    "{HOME}/Library/Mobile Documents",
    "{HOME}/Library/CloudStorage",
    "{HOME}/Dropbox",
    "{HOME}/Google Drive",
    "{HOME}/OneDrive",
    "{HOME}/Nextcloud",
    "{HOME}/pCloud",
    "{HOME}/Box",
)


def norm(path: str) -> str:
    """Canonical comparison key: absolute, links resolved, case folded on Windows."""
    return os.path.normcase(os.path.realpath(os.path.abspath(path)))


def _parts(key: str) -> list[str]:
    if sys.platform == "win32":
        return [part for part in os.path.splitdrive(key)[1].strip("\\").split("\\") if part]
    return [part for part in key.strip("/").split("/") if part]


def hard_prefixes() -> list[str]:
    """Expanded locations that are never cleanup targets on this host."""
    env = catalogue.env_map()
    templates = _WINDOWS_PREFIXES if sys.platform == "win32" else _POSIX_PREFIXES
    return [template.format_map(env) for template in templates]


def is_link(path: str) -> bool:
    """True for symlinks, junctions and other reparse points."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if os.path.islink(path):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & _REPARSE_POINT)


def protected_reason(path: str) -> str | None:
    """Why `path` must not be deleted, or `None` when it may be considered."""
    key = norm(path)
    parts = _parts(key)
    if not parts:
        return "the volume root itself"
    for prefix in hard_prefixes():
        prefix_key = norm(prefix)
        if key == prefix_key or key.startswith(prefix_key + os.sep):
            return f"protected location: {prefix}"
    for part in parts:
        lowered = part.lower()
        if lowered in PROTECTED_NAMES:
            return f"protected name: {part}"
        if lowered.startswith("onedrive") or lowered in CLOUD_NAMES:
            return f"cloud-sync folder: {part}"
    if os.path.splitext(parts[-1])[1].lower() in PROTECTED_EXTENSIONS:
        return "protected file type"
    return None


def file_blocked(name: str) -> bool:
    """True when a single file inside an approved target must still be kept."""
    lowered = name.lower()
    return lowered in PROTECTED_NAMES or os.path.splitext(lowered)[1] in PROTECTED_EXTENSIONS


def validate_target(path: str, rule: catalogue.Rule, drives: list[str] | None = None) -> str | None:
    """Return why `path` must not be deleted for `rule`, or `None`."""
    key = norm(path)
    allowed = [norm(candidate) for candidate in catalogue.rule_paths(rule, drives)]
    if not any(key == candidate or key.startswith(candidate + os.sep) for candidate in allowed):
        return "outside the catalogue paths of the rule"
    if is_link(path):
        return "target is a link"
    return protected_reason(path)


def validate_artifact(path: str, rule: catalogue.ArtifactRule) -> str | None:
    """Return why an artifact directory must not be deleted, or `None`."""
    parent, name = os.path.split(os.path.abspath(path))
    if catalogue.artifact_for_name(name) is not rule:
        return "name does not match the artifact rule"
    if is_link(path):
        return "target is a link"
    reason = protected_reason(path)
    if reason:
        return reason
    if not os.path.isdir(path):
        return "not a directory"
    return None

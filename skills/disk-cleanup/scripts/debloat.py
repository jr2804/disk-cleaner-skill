#!/usr/bin/env python3
"""Inventory the Windows components that can be de-bloated (read-only).

Lists Store apps, optional features, capabilities, services, start-up entries,
logon tasks and the system-level space holders, each with the exact command
that would change it. Nothing is removed, disabled or stopped here: most of
these changes need elevation and all of them need the user's decision.
`references/windows-debloat.md` explains how to judge the rows.

Examples:
    uv run scripts/debloat.py
    uv run scripts/debloat.py --apps --sizes
    uv run scripts/debloat.py --system --json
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
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from dclean import sizes, sysinfo, text

KEEP_PREFIXES = (
    "Microsoft.DesktopAppInstaller",
    "Microsoft.WindowsStore",
    "Microsoft.SecHealthUI",
    "Microsoft.AAD.BrokerPlugin",
    "Microsoft.AccountsControl",
    "Microsoft.WinAppRuntime",
    "MicrosoftCorporationII.WinAppRuntime",
    "Microsoft.VCLibs",
    "Microsoft.NET.Native",
    "Microsoft.UI.Xaml",
    "Microsoft.Windows.ShellExperienceHost",
    "Microsoft.Windows.StartMenuExperienceHost",
    "Microsoft.Windows.Search",
    "Microsoft.Windows.CloudExperienceHost",
    "Microsoft.Windows.OOBENetwork",
    "Microsoft.LockApp",
    "Microsoft.MicrosoftEdge",
    "Microsoft.Edge",
    "Microsoft.Winget",
    "MicrosoftCorporationII.WindowsSubsystemForLinux",
    "Microsoft.WindowsCalculator",
    "Microsoft.WindowsNotepad",
    "Microsoft.WindowsTerminal",
    "Microsoft.PowerShell",
    "Microsoft.HEVCVideoExtension",
    "Microsoft.AV1VideoExtension",
    "Microsoft.MPEG2VideoExtension",
    "Microsoft.WebMediaExtensions",
    "Microsoft.RawImageExtension",
    "Microsoft.HEIFImageExtension",
    "Microsoft.WebpImageExtension",
    "Microsoft.VP9VideoExtensions",
    "Microsoft.LanguageExperiencePack",
    "Microsoft.Windows.Client",
    "MicrosoftWindows.Client",
    "windows.immersivecontrolpanel",
    "Microsoft.XboxGameCallableUI",
    "Microsoft.Paint",
    "Microsoft.StorePurchaseApp",
    "Microsoft.Office.",
    "Microsoft.OneDriveSync",
    "Microsoft.WidgetsPlatformRuntime",
    "MicrosoftWindows.CrossDevice",
    "Microsoft.ApplicationCompatibilityEnhancements",
    "RealtekSemiconductorCorp.",
    "MicrosoftCorporationII.",
    "Microsoft.Windows.Apprep",
    "Microsoft.AssignedAccessLockApp",
    "Microsoft.CredDialogHost",
    "Microsoft.AsyncTextService",
    "Microsoft.BioEnrollment",
    "Microsoft.ECApp",
    "Microsoft.EdgeDevtoolsPlugin",
    "Microsoft.MicrosoftEdgeDevToolsClient",
    "Microsoft.Win32WebViewHost",
    "Microsoft.Windows.CapturePicker",
    "Microsoft.Windows.NarratorQuickStart",
    "Microsoft.Windows.ParentalControls",
    "Microsoft.Windows.PeopleExperienceHost",
    "Microsoft.Windows.PinningConfirmationDialog",
    "Microsoft.Windows.PrintQueueActionCenter",
    "Microsoft.Windows.SecureAssessmentBrowser",
    "Microsoft.Windows.XGpuEjectDialog",
    "Windows.CBSPreview",
    "Windows.PrintDialog",
    "MicrosoftWindows.61869",
    "Microsoft.WinAppRuntime",
)
REVIEW_SERVICES: dict[str, tuple[str, str]] = {
    "DiagTrack": ("Connected User Experiences and Telemetry", "sends diagnostic data; little effect on daily work"),
    "dmwappushservice": ("WAP Push Message Routing", "telemetry helper; usually already stopped"),
    "SysMain": ("SysMain (Superfetch)", "preloads apps into memory; little use on an SSD, helps on a hard disk"),
    "WSearch": ("Windows Search", "indexes files; disabling removes Start menu search and slows Explorer search"),
    "Spooler": ("Print Spooler", "only when no printer and no Print to PDF is used"),
    "Fax": ("Fax", "rarely used"),
    "MapsBroker": ("Downloaded Maps Manager", "offline maps updates"),
    "RetailDemo": ("Retail Demo Service", "only for store demo units"),
    "PhoneSvc": ("Phone Service", "used by Phone Link"),
    "XblAuthManager": ("Xbox Live Auth Manager", "only for Xbox games and the Game Bar"),
    "XblGameSave": ("Xbox Live Game Save", "only for Xbox games"),
    "XboxGipSvc": ("Xbox Accessory Management", "only for Xbox controllers"),
    "XboxNetApiSvc": ("Xbox Live Networking Service", "only for Xbox games"),
    "WerSvc": ("Windows Error Reporting", "crash reports; disabling hides application crashes"),
    "WpcMonSvc": ("Parental Controls", "only for family safety"),
    "wisvc": ("Windows Insider Service", "only for Insider builds"),
    "TabletInputService": ("Touch Keyboard and Handwriting Panel", "not needed on a desktop without touch"),
    "WbioSrSvc": ("Windows Biometric Service", "only for fingerprint or face sign-in"),
    "NduSvc": ("Network Data Usage Monitor", "data usage statistics in Task Manager"),
}
SECTIONS = ("apps", "features", "capabilities", "services", "startup", "tasks", "system")


def powershell(script: str, timeout: int = 300) -> tuple[int, str]:
    """Run a read-only PowerShell script with Windows PowerShell and return (exit code, output)."""
    executable = shutil.which("powershell") or shutil.which("pwsh")
    if not executable:
        return 1, "PowerShell not found"
    wrapped = "[Console]::OutputEncoding = [Text.Encoding]::UTF8; " + script
    try:
        done = subprocess.run([executable, "-NoProfile", "-NonInteractive", "-Command", wrapped], capture_output=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)
    return done.returncode, (done.stdout + done.stderr).decode("utf-8", errors="replace").strip()


def ps_json(script: str) -> tuple[list[dict[str, Any]], str]:
    """Run a PowerShell query that ends in ConvertTo-Json; return (rows, error)."""
    code, out = powershell(script + " | ConvertTo-Json -Depth 3 -Compress")
    if code != 0 or not out:
        return [], " ".join(out.split())[:300] or f"exit {code}"
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        return [], " ".join(out.split())[:300]
    return ([data] if isinstance(data, dict) else data), ""


def _verdict(name: str, non_removable: bool) -> str:
    if non_removable:
        return "keep"
    return "keep" if name.startswith(KEEP_PREFIXES) else "review"


def apps(with_sizes: bool) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Store apps of the current user and provisioned packages."""
    rows, error = ps_json(
        "Get-AppxPackage | Where-Object { -not $_.IsFramework } | Select-Object Name, PackageFullName, Version, NonRemovable, InstallLocation"
    )
    notes = [f"Get-AppxPackage: {error}"] if error else []
    for row in rows:
        row["verdict"] = _verdict(str(row.get("Name", "")), bool(row.get("NonRemovable")))
        row["remove"] = f"Remove-AppxPackage -Package '{row.get('PackageFullName')}'"
        location = row.get("InstallLocation")
        row["bytes"] = sizes.measure(location).bytes if with_sizes and location and os.path.isdir(location) else None
    provisioned, error = ps_json("Get-AppxProvisionedPackage -Online | Select-Object DisplayName, PackageName")
    if error:
        notes.append(f"Get-AppxProvisionedPackage needs an elevated shell: {error}")
    for row in provisioned:
        row["remove"] = f"Remove-AppxProvisionedPackage -Online -PackageName '{row.get('PackageName')}'"
    rows.sort(key=lambda row: (-(row.get("bytes") or 0), str(row.get("Name"))))
    return rows, provisioned, notes


def features() -> tuple[list[dict[str, Any]], list[str]]:
    """Enabled optional features."""
    rows, error = ps_json("Get-WindowsOptionalFeature -Online | Where-Object State -eq 'Enabled' | Select-Object FeatureName, State")
    notes = [f"Get-WindowsOptionalFeature needs an elevated shell: {error}"] if error else []
    for row in rows:
        row["disable"] = f"Disable-WindowsOptionalFeature -Online -FeatureName '{row.get('FeatureName')}' -NoRestart"
    rows.sort(key=lambda row: str(row.get("FeatureName")))
    return rows, notes


def capabilities() -> tuple[list[dict[str, Any]], list[str]]:
    """Installed Windows capabilities (language packs, legacy tools)."""
    rows, error = ps_json("Get-WindowsCapability -Online | Where-Object State -eq 'Installed' | Select-Object Name, State")
    notes = [f"Get-WindowsCapability needs an elevated shell: {error}"] if error else []
    for row in rows:
        row["remove"] = f"Remove-WindowsCapability -Online -Name '{row.get('Name')}'"
    rows.sort(key=lambda row: str(row.get("Name")))
    return rows, notes


def services() -> tuple[list[dict[str, Any]], list[str]]:
    """Services that are commonly disabled, with what each one does."""
    rows, error = ps_json("Get-CimInstance Win32_Service | Select-Object Name, DisplayName, StartMode, State")
    notes = [f"Get-CimInstance Win32_Service: {error}"] if error else []
    found = []
    for row in rows:
        name = str(row.get("Name", ""))
        key = next((candidate for candidate in REVIEW_SERVICES if candidate.lower() == name.lower()), None)
        if key is None:
            continue
        what, caveat = REVIEW_SERVICES[key]
        found.append(
            {
                "name": key,
                "display": row.get("DisplayName"),
                "start": row.get("StartMode"),
                "state": row.get("State"),
                "what": what,
                "caveat": caveat,
                "disable": f"Set-Service -Name {key} -StartupType Disabled; Stop-Service -Name {key}",
                "restore": f"Set-Service -Name {key} -StartupType Automatic; Start-Service -Name {key}",
            }
        )
    found.sort(key=lambda row: row["name"])
    return found, notes


def startup() -> tuple[list[dict[str, Any]], list[str]]:
    """Programs that start with Windows."""
    rows, error = ps_json("Get-CimInstance Win32_StartupCommand | Select-Object Name, Command, Location")
    notes = [f"Win32_StartupCommand: {error}"] if error else []
    for row in rows:
        row["disable"] = "Task Manager > Startup apps > select > Disable"
    rows.sort(key=lambda row: str(row.get("Name")))
    return rows, notes


def tasks() -> tuple[list[dict[str, Any]], list[str]]:
    """Enabled scheduled tasks that run at logon or at boot."""
    script = (
        "Get-ScheduledTask | Where-Object { $_.State -ne 'Disabled' -and "
        "($_.Triggers | Where-Object { $_.CimClass.CimClassName -match 'Logon|Boot' }) } | "
        "Select-Object TaskName, TaskPath, State"
    )
    rows, error = ps_json(script)
    notes = [f"Get-ScheduledTask: {error}"] if error else []
    for row in rows:
        row["disable"] = f"Disable-ScheduledTask -TaskName '{row.get('TaskName')}' -TaskPath '{row.get('TaskPath')}'"
    rows.sort(key=lambda row: f"{row.get('TaskPath')}{row.get('TaskName')}")
    return rows, notes


def system() -> tuple[dict[str, Any], list[str]]:
    """System-level space holders that only supported tools may change."""
    notes: list[str] = []
    info: dict[str, Any] = {}
    drive = os.environ.get("SystemDrive", "C:")
    for name, path in (
        ("hiberfil", os.path.join(drive + os.sep, "hiberfil.sys")),
        ("pagefile", os.path.join(drive + os.sep, "pagefile.sys")),
        ("windows_old", os.path.join(drive + os.sep, "Windows.old")),
    ):
        result = sizes.measure(path)
        info[name] = {"path": path, "bytes": result.bytes, "denied": result.denied}
    code, out = powershell("Dism.exe /Online /Cleanup-Image /AnalyzeComponentStore", timeout=600)
    info["component_store"] = {"analyze": " ".join(out.split())[-600:], "elevated": code == 0}
    if code != 0:
        notes.append("Dism /AnalyzeComponentStore needs an elevated shell")
    code, out = powershell("vssadmin list shadowstorage")
    info["shadow_storage"] = {"output": " ".join(out.split())[-600:], "elevated": code == 0}
    if code != 0:
        notes.append("vssadmin list shadowstorage needs an elevated shell")
    if shutil.which("wsl"):
        code, out = powershell("wsl --list --verbose")
        info["wsl"] = " ".join(out.replace("\x00", "").split())[:600]
    if shutil.which("docker"):
        code, out = powershell("docker system df")
        info["docker"] = " ".join(out.split())[:600]
    return info, notes


def _rows(rows: list[dict[str, Any]], columns: list[tuple[str, str]]) -> str:
    return text.md_table([label for _, label in columns], [[_fmt(row.get(key)) for key, _ in columns] for row in rows])


def _fmt(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int) and value > 100_000:
        return text.human(value)
    return "-" if value is None else str(value)


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for section in SECTIONS:
        parser.add_argument(f"--{section}", action="store_true", help=f"include the {section} section")
    parser.add_argument("--sizes", action="store_true", help="measure the install folder of every Store app (slower)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of tables")
    parser.add_argument("--out", metavar="FILE", help="also write the JSON result to this file")
    args = parser.parse_args(argv)
    if not sysinfo.IS_WINDOWS:
        print("debloat.py inventories Windows components only; on Linux and macOS see references/linux.md and references/macos.md")
        return 0
    wanted = [section for section in SECTIONS if getattr(args, section)] or list(SECTIONS)
    result: dict[str, Any] = {"generated_at": text.now_iso(), "elevated": sysinfo.is_elevated(), "notes": []}
    if "apps" in wanted:
        result["apps"], result["provisioned"], notes = apps(args.sizes)
        result["notes"] += notes
    if "features" in wanted:
        result["features"], notes = features()
        result["notes"] += notes
    if "capabilities" in wanted:
        result["capabilities"], notes = capabilities()
        result["notes"] += notes
    if "services" in wanted:
        result["services"], notes = services()
        result["notes"] += notes
    if "startup" in wanted:
        result["startup"], notes = startup()
        result["notes"] += notes
    if "tasks" in wanted:
        result["tasks"], notes = tasks()
        result["notes"] += notes
    if "system" in wanted:
        result["system"], notes = system()
        result["notes"] += notes
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text.dumps(result), encoding="utf-8")
    if args.json:
        print(text.dumps(result))
        return 0
    print(f"disk-cleanup debloat inventory  {result['generated_at']}  elevated: {'yes' if result['elevated'] else 'no'}")
    if "apps" in result:
        review = [row for row in result["apps"] if row["verdict"] == "review"]
        keep = len(result["apps"]) - len(review)
        print(f"\napps: {len(review)} to review, {keep} to keep (system, runtime, codec, shell)")
        print(_rows(review, [("Name", "name"), ("Version", "version"), ("bytes", "size"), ("remove", "remove (current user)")]))
        if result["provisioned"]:
            print(f"\nprovisioned for new users ({len(result['provisioned'])}; removal needs elevation)")
            print(_rows(result["provisioned"], [("DisplayName", "name"), ("remove", "remove (all users)")]))
    if "features" in result:
        print(f"\noptional features enabled ({len(result['features'])})")
        print(_rows(result["features"], [("FeatureName", "feature"), ("disable", "disable (elevated)")]))
    if "capabilities" in result:
        print(f"\ncapabilities installed ({len(result['capabilities'])})")
        print(_rows(result["capabilities"], [("Name", "capability"), ("remove", "remove (elevated)")]))
    if "services" in result:
        print(f"\nservices to review ({len(result['services'])})")
        print(_rows(result["services"], [("name", "service"), ("start", "start"), ("state", "state"), ("what", "what"), ("caveat", "caveat")]))
    if "startup" in result:
        print(f"\nstart-up entries ({len(result['startup'])})")
        print(_rows(result["startup"], [("Name", "name"), ("Location", "where"), ("Command", "command")]))
    if "tasks" in result:
        print(f"\nlogon and boot tasks ({len(result['tasks'])})")
        print(_rows(result["tasks"], [("TaskPath", "path"), ("TaskName", "task"), ("State", "state")]))
    if "system" in result:
        info = result["system"]
        print("\nsystem space holders")
        print(
            text.md_table(
                ["what", "size", "path"], [[name, text.human(info[name]["bytes"]), info[name]["path"]] for name in ("hiberfil", "pagefile", "windows_old")]
            )
        )
        for key in ("component_store", "shadow_storage", "wsl", "docker"):
            if key in info:
                value = info[key]
                print(f"\n{key}: {value if isinstance(value, str) else value.get('analyze') or value.get('output')}")
    for note in result["notes"]:
        print(f"note: {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

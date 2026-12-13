# De-bloating Windows components

De-bloating means removing or disabling things Windows installs by default. None of it frees
much space compared with temp files, caches and build output, and all of it can break a
workflow. Treat it as a separate decision group after the space question is solved.

`uv run scripts/debloat.py` builds the inventory and changes nothing. It lists what exists on
this machine; names differ between Windows versions and editions.

```bash
uv run scripts/debloat.py                 # everything
uv run scripts/debloat.py --apps --sizes  # Store apps with their install sizes
uv run scripts/debloat.py --services      # the short list of services to review
uv run scripts/debloat.py --system        # component store, shadow storage, hiberfil, WSL
```

Several queries (`Get-AppxProvisionedPackage`, `Get-WindowsOptionalFeature`,
`Get-WindowsCapability`, `Dism /AnalyzeComponentStore`, `vssadmin`) need an elevated shell;
without it the script says so and continues with the rest.

## Decision rules

- Remove what the user does not use, not what a list on the internet calls bloat.
- Never remove runtimes, the Store, App Installer (`winget`), security components, codecs,
  shell components or anything marked `NonRemovable`. `debloat.py` marks them `keep`.
- A managed machine (Intune, Company Portal, group policy) may put removed packages back.
- One change at a time, with the restore command written down, then a reboot before the next.
- Disabling a service is reversible; uninstalling a provisioned app for all users is not.
- Space is rarely the goal: say how much a step frees (often a few hundred MB) before proposing it.

## Store apps (`--apps`)

| verdict | meaning                           | command                                                                     |
| ------- | --------------------------------- | --------------------------------------------------------------------------- |
| review  | ordinary app, user decides        | `Remove-AppxPackage -Package '<PackageFullName>'` (current user)            |
| keep    | system, runtime, codec, shell     | none                                                                        |

`Remove-AppxProvisionedPackage -Online -PackageName '<name>'` (elevated) stops the app from
being installed for new users; it does not remove it from existing profiles. Consumer builds
commonly carry Xbox and gaming overlays, Solitaire, Bing News and Weather, Get Started, Get
Help, Maps, Mixed Reality, 3D Viewer, Skype, Phone Link, Cortana, People, Feedback Hub, Office
Hub, Clipchamp, legacy media apps, Sticky Notes, To Do, Power Automate, Quick Assist and the
old OneNote. Each name has to appear in the live inventory before it is proposed; a package that
is absent is not a finding.

## Optional features and capabilities (`--features`, `--capabilities`)

Features are Windows components; capabilities are language packs, fonts and legacy tools.

```powershell
Disable-WindowsOptionalFeature -Online -FeatureName '<name>' -NoRestart   # elevated
Remove-WindowsCapability -Online -Name '<name>'                          # elevated
```

Typical candidates when unused: Windows Subsystem for Linux, Virtual Machine Platform, Windows
Sandbox, Hyper-V, WordPad, Windows Media Player, Legacy Components, DirectPlay, Telnet and TFTP
clients, Print to PDF (only when no PDF printing is wanted), extra keyboard language packs.
Ask what the machine is for before touching virtualisation: Docker Desktop, WSL2, Android
emulators and Windows Sandbox all need it.

## Services (`--services`)

| service           | what it does                | disable only when                                   |
| ----------------- | --------------------------- | --------------------------------------------------- |
| `DiagTrack`       | telemetry                   | always fine, no user-visible effect                  |
| `dmwappushservice` | telemetry helper           | already stopped on most builds                       |
| `SysMain`         | preloads apps into memory   | system disk is an SSD                                |
| `WSearch`         | file and Start menu search  | the user accepts slower search                       |
| `Spooler`         | printing                    | no printer and no Print to PDF                       |
| `Fax`, `RetailDemo`, `MapsBroker`, `PhoneSvc` | niche | unused                               |
| `Xbl*`, `Xbox*`   | Xbox and Game Bar           | no Xbox games                                        |
| `WerSvc`          | error reporting             | nobody analyses crashes                               |
| `WpcMonSvc`       | family safety               | no child accounts                                     |
| `wisvc`           | Insider builds              | not an Insider                                        |

Never disable `WlanSvc` (Wi-Fi), `BFE` and `MpsSvc` (firewall), `WinDefend` and its helpers,
`wuauserv`, `BITS`, `UsoSvc` (updates), `CryptSvc`, `RpcSs`, `DcomLaunch`, `PlugPlay`,
`ProfSvc`, `Audiosrv`, `LanmanWorkstation`, `Dnscache`, `DHCP`. Disabling one of these breaks
the machine or its security for no measurable space.

```powershell
Set-Service -Name DiagTrack -StartupType Disabled; Stop-Service -Name DiagTrack    # elevated
Set-Service -Name DiagTrack -StartupType Automatic; Start-Service -Name DiagTrack  # restore
```

## Start-up entries and logon tasks (`--startup`, `--tasks`)

Start-up entries cost boot time and memory, not disk. To disable one: Task Manager > Startup
apps, or `Disable-ScheduledTask -TaskName '<name>' -TaskPath '<path>'` (elevated for system
tasks). Updaters, tray tools and helpers of uninstalled programs are the usual candidates. Do
not disable tasks under `\Microsoft\Windows\` unless their purpose is known.

## What not to do

- No "debloat scripts" from the internet, no registry imports, no tools that edit system files.
- No disabling of Defender, the firewall or Windows Update to save resources.
- No deleting inside `C:\Windows`, `C:\Program Files` or `C:\ProgramData` to remove an app.
- No removing `Microsoft.DesktopAppInstaller`, `Microsoft.WindowsStore` or the UI and VC
  runtimes: Store apps and `winget` stop working.
- No service disabled "to free RAM": a stopped service frees megabytes and breaks features.

## Closing the loop

After a change, reboot once and verify the workflows the user named: printing, search, Wi-Fi,
games, Docker, WSL, the company portal. Report each change with its restore command.

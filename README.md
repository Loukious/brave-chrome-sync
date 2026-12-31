# Brave Chrome Sync

Windows x64 builds of Brave with Loukious's Chromium Google sign-in and Sync
patches. The original patch set was tested successfully with Google Sync.
This is an independent build and release repository, not an official Brave
distribution.

The source checkout used to create the patches was Brave Nightly **v1.99.8**
(`9cc0476e9506f93ff6921b0afed668d048f07313`). All four local commits are
maintained in `patches/series`, including the Windows patch-parser and Wintun
build fixes. The fifth and sixth patches add GitHub updates to the Windows
browser in both release and local build configurations. The seventh lets this
independent release build omit unused Brave backend keys.
Patch 0009 makes direct launches of the packaged executable use the same profile
as its shortcuts.
Patch 0010 registers taskbar windows with the installer's application identity
and launches pinned windows through the stable launcher.
Google credentials and local browser profiles are excluded. The Brave client
service key is supplied through an Actions secret and compiled into the browser.

The current patch base and minimum automatically selected source is **v1.104.41**
(Chromium 160). Patch 0001 follows its nested Lit Settings templates and removes
the Brave Sync rewrites that would override Chromium's Google account flow.
Upstream also fixed the Wintun hook Python path (replacing patches 0003 and 0004)
and detached-tab DevTools context lookup (replacing patch 0008). Earlier patch
revisions remain available in Git history.

## Automated builds

Every day at 04:23 UTC, a small scheduler checks for an active or queued browser
build, including checkpoint recovery on another branch. If one exists, it exits
without queuing another build. Otherwise it starts a build that finds the newest
published version on the configured Brave source channel. The source default is **Nightly**, matching
the patch base. Our browser ships as **Release**, with orange release branding,
the full version number, `is_official_build=true`, and non-component binaries.
Source selection follows Brave Nightly, independently of our release branding.
Pushes and merges run validation checks without starting or queuing a browser
build. Changes are included in the next daily build, or an explicitly requested
manual build. You can select a specific published upstream tag with **Actions →
Sync Brave, build Windows x64, release → Run workflow**. Manual build requests
remain serialized behind an existing build and never cancel its progress.

When a build fails, its last job opens an issue labelled `build-failure`, assigned
to the repository owner, with the failed step and the relevant log lines. Further
failures comment on the same issue, and the next successful run closes it.

The workflow:

1. Resolves the upstream tag to an immutable `brave-core` commit.
2. Replays every patch on a fresh checkout. A conflict fails before the browser
   build starts; patches are never silently omitted.
3. Initializes the matching Chromium source and Brave dependencies.
4. Builds Windows x64 across up to 16 sequential jobs, each compiling for up to
   210 minutes and then checkpointing the initialized source and build output.
5. Builds the bundled updater and Windows installer, then starts both the
   packaged and installed browser headlessly and checks their DevTools endpoints.
6. Checks archive integrity, SHA-256 checksums, and source provenance, then
   publishes the completed release. Failed or unfinished builds produce no
   public release.

The controller repository stays small. Upstream Brave and Chromium are fetched
at build time, with the maintained patch series applied on top. There is no
second full Chromium repository to push or merge. The source for each shipped
Brave build is included as `patched-brave-core.tar.gz`; the matching Chromium
version, upstream commit, patch digest, and build settings are recorded in
`build-metadata.json`.

Release tags look like `v1.99.9-sync.r2.0123456789ab`. The suffix identifies the
patch revision and a digest of the build inputs. Completed identical builds are
skipped, and published release assets are never overwritten. `release_channel`
controls our installer, update feed and GitHub prerelease flag independently
of `upstream_channel`, which selects Brave source versions.

## Resource limits

The design follows the sequential checkpoint approach in
[Veil-Chromium](https://github.com/Maishan-Inc/Veil-Chromium) and
[ungoogled-chromium-windows](https://github.com/ungoogled-software/ungoogled-chromium-windows).
It uses two compile workers, one linker, no debug symbols, no PGO/LTO, and the
portable ZIP compilation target, then packages a small independent Inno Setup
installer; it avoids Chromium's full installer and symbol archive targets.
At the stage deadline, the build receives CTRL_BREAK in an isolated hidden
console and gets up to two minutes to stop. A Windows job tracks the entire
build process tree, including children whose parents already exited. The stage
archives only after all children stop; a stuck process causes a failure instead
of a checkpoint containing files that are still being written.

The checkpoint workspace stays at `D:\b`. The gclient checkout lives at
`D:\b\checkout`, with Git and tool caches under the sibling `D:\b\cache`.
This keeps the Git cache outside the checkout as depot_tools requires, while
preserving both together across stages, including Git object references,
source timestamps and pnpm symlinks. Windows and Linux tests restore a real
Git checkout that borrows objects from this cache and verify it with `git fsck`.
Checkpoints use PAX format to preserve subsecond timestamps; Windows tar's
default format rounds them to whole seconds. Each compilation stage also uploads
Siso's rebuild explanations and metrics as a small diagnostic artifact.
Checkpoint creation streams Unicode PAX headers through Python with gzip level 1,
preserving exact timestamps, hard links and native directory links/junctions.
It avoids Windows tar's Unicode crashes and archive-self file matches. Changed
inputs, write failures, incomplete tar members, missing end markers, and gzip
checksum errors fail the checkpoint before upload. A size
and SHA256 manifest is checked before extraction. Vendored Cargo file checksums
are validated before archiving and after restore.
Checkpoint downloads use eight concurrent connections with 64 MiB byte ranges.
Each range resumes at its last received byte after an interruption, with a
refreshed signed download URL and up to eight attempts within the 120-minute step
limit. Connections time out after 30 seconds without data; connections below
256 KiB/s over 30 seconds are replaced instead of waiting on a slow stream.
Progress reports show bytes received, independently of the preallocated file size.
The complete artifact SHA256 and ZIP checks pass before extraction; the existing
tar/gzip and checkpoint manifest checks still run before restoring the build tree.
Windows validation uploads and downloads a 128 MiB fixture through real GitHub
artifact storage, checking parallel ranges and both artifact/checkpoint checksums.
Local HTTP tests exercise disconnects and slow trickling responses. An optional
Postman storage simulation can be run with
`postman simulation run postman/simulations/checkpoint-download.sim.yaml --port 4900 --output ndjson`,
then `python tests/run_checkpoint_simulation.py`.
Restore uses Python's Unicode filesystem APIs instead of Windows tar's filename
conversion, preserving exact PAX modification times and native file/directory
links. Absolute links within the restore tree are converted to equivalent relative
links. Siso's named log-file aliases into the runner's temporary directory are
preserved as pointers; their external log files are never read or extracted.
Other paths and link targets outside the restore tree are rejected. Link headers
are checked during checkpoint verification before any build files are extracted.
Each Windows job records its deadline before toolchain setup or download.
Compilation uses up to 210 minutes of the remaining time, reserving 90 minutes for
checkpoint creation or packaging and upload, plus a ten-minute margin before
GitHub's six-hour job limit. A slow transfer therefore reduces that job's compile
time instead of consuming the time needed to save progress.

Standard hosted runner compute is
[free for public repositories](https://docs.github.com/en/actions/reference/runners/github-hosted-runners).
[Each hosted job is limited to six hours](https://docs.github.com/en/actions/reference/limits).
Checkpoint transfer and source initialization consume part of that budget.
The newest two checkpoints are retained after each successful handoff, so the
previous stage remains available if the latest checkpoint fails. All artifacts
expire after five days, and successful publication removes the final artifact.

To recover an interrupted run, dispatch the build workflow with its explicit
`upstream_tag`, the earlier `resume_run_id`, and its `resume_stage` checkpoint
number. Recovery checks the original pipeline identity and requires identical
existing browser patches, source preparation, GN settings, channel, and toolchain.
Appended patches limited to ordinary Brave C++ files, the native Sync browser
registration header, and build-time Lit template overrides can be replayed onto
a verified checkpoint before compiling. Changed
templates invalidate the native Chromium input so cached HTML is regenerated.
Modified or reordered patches and changes
that require source initialization are rejected.
Updater or checkpoint-handling changes can reuse the existing browser objects.
Legacy checkpoints without an integrity manifest require this explicit recovery
path and a complete tar/gzip validation before extraction. The earlier run's
checkpoint is retained during recovery.

Each source revision compiles the patched native Windows shell integration object,
then type-checks the Settings UI, before building the complete browser. These
results survive stage checkpoints, and all three phases share one stage time
budget. Pull requests replay patches against the maintained base and newest
upstream. Profile-menu patch tests
also change the neighboring icon and function body to ensure unrelated Brave
UI changes do not break the Google account hook. Changes to the hook itself
still fail patch validation and require review; new upstream conflicts cannot
be ruled out while following Nightly.
The Settings DOM tests execute the maintained menu override and Brave's actual
main-page Lit mangler on matching Chromium templates. They check that the Google
account entry/view survives, Search and Extensions remain reachable, and the
Brave Sync menu/view is absent.
The native registration smoke test uses Chromium's real Windows header wrapper
and macro guards, catching Windows SDK macro collisions before browser builds.

**This does not guarantee that Brave fits on a free runner.** Brave has a larger
dependency tree than ungoogled Chromium. GitHub documents 16 GB RAM and 14 GB
SSD storage for standard public Windows runners; a particular image may offer
more free disk. The first `windows-2025-vs2026` run showed approximately 29 GiB
free on C: and 220 GiB on D:, so the build and its caches use D:. This is an
observed runner allocation, not a guaranteed capacity. Initialization,
compilation, or checkpoint compression may
exceed available disk, memory, or the six-hour budget. Full-source checkpoints
can be large, and Actions artifact storage can incur charges beyond your
account's allowance. No billing settings or paid runners are enabled by this
repository. Check your existing GitHub budget and storage limits before
relying on recurring builds.

The default runner is `windows-2025-vs2026`, because current Chromium requires
Visual Studio 2026. Set `runner` in `config.json` to a provisioned Windows runner
label if hosted capacity proves insufficient. A larger runner requires a
GitHub billing configuration; a self-hosted runner requires its own machine.
The checkpoint workflow expects fresh runners with no pre-existing `D:\b`.
No host caches, installed toolchains, or existing output directories are removed
to gain space.

## Install and update from GitHub

Download and run **`brave-chrome-sync-<tag>-windows-x64-setup.exe`** from
[Releases](https://github.com/Loukious/brave-chrome-sync/releases).
It installs for your Windows account, adds Start Menu shortcuts and an optional
desktop shortcut, and enables GitHub updates. No administrator privileges,
PowerShell installation, or .NET installation are needed.

Open **About Brave** (`brave://settings/help`) to check and download updates.
The page shows progress and then **Relaunch**. Relaunch selects the staged
version after the browser exits, preserving your profile and session.
Startup and six-hour background checks also stage updates automatically.
If Windows declines the scheduled task, startup and About checks remain active.

The installer uses `%LOCALAPPDATA%\Programs\BraveChromeSync-release` by default
and keeps an independent profile at `%LOCALAPPDATA%\BraveChromeSync\User Data`.
Updates use verified ZIP payloads from this repository's published releases,
install versions side by side, retain the previous version, and never replace
the running executable. The profile is retained across updates and uninstall.
The launcher removes obsolete payloads after startup/activation, retaining the
current and previous versions, a pending update, and versions used by a running
browser or updater. It defers locked files, redirected paths, unknown version
identities and directories containing browser profile data. To review a local
cleanup, run `SyncBrowser.exe --cleanup-versions --dry-run`; the installation's
`version-cleanup.json` lists the proposed removals. Omit `--dry-run` to apply it.

Windows uses one **Brave Chrome Sync** Default Apps entry and stable launcher
handlers. The browser's default check resolves the effective Windows handler,
and its **Make default** button opens that existing entry. Startup migrates
duplicate Brave registrations belonging to this installation while preserving
their old ProgIDs as aliases, so existing user selections remain valid. Other
Brave installations and Windows UserChoice selections are preserved. Desktop,
Start Menu and taskbar shortcut icons are refreshed to the retained version.
The binaries are currently unsigned.

For portable use, extract the release ZIP manually, or use PowerShell 7 and
the two optional scripts included with the release:

```powershell
pwsh -File .\Update-BraveChromeSync.ps1
pwsh -File .\Start-BraveChromeSync.ps1
```

The PowerShell portable launcher checks at launch and falls back to the installed
version when offline. The Windows installer provides the About-page experience;
portable copies without an installer manifest use the script-based update path.
For custom portable repositories or locations:

```powershell
pwsh -File .\Update-BraveChromeSync.ps1 -Repository owner/repo -InstallRoot D:\Browser
pwsh -File .\Start-BraveChromeSync.ps1 -InstallRoot D:\Browser
```

The installed updater stays on this repository and its installation channel.
Brave's Omaha browser updater is disabled through explicit GN arguments.
Component updates, such as filter lists, are separate from browser executable
updates. See [update behavior and recovery](docs/UPDATING.md).

The uBlock Origin toggle in Settings uses Brave's signed package and original
extension ID. Builds require the `BRAVE_SERVICES_KEY` Actions secret; the workflow
checks the authenticated manifest before compilation and again before packaging.
See [extension service configuration](docs/EXTENSIONS.md).

## Google credentials

Release builds take the tested desktop Google application configuration from
the `GOOGLE_API_KEY`, `GOOGLE_DEFAULT_CLIENT_ID` and
`GOOGLE_DEFAULT_CLIENT_SECRET` GitHub Secrets. It is included in the browser
and launcher, so sign-in remains enabled during upgrades from older launchers
and through direct browser launches. Users do not need environment variables.
This is application configuration, not account passwords or sign-in tokens.

Custom runtime overrides remain supported:

```powershell
$env:GOOGLE_API_KEY = 'your-working-api-key'
$env:GOOGLE_DEFAULT_CLIENT_ID = 'your-working-client-id'
$env:GOOGLE_DEFAULT_CLIENT_SECRET = 'your-working-client-secret'
pwsh -File .\Start-BraveChromeSync.ps1
```

Do not commit these values. Desktop application configuration is part of the
distributed binaries and cached build inputs. User account credentials and
profiles are never included in releases or checkpoints. Runtime variables are
supported by [Chromium](https://www.chromium.org/developers/how-tos/api-keys/).
The original successful Sync test validates the starting patch set; every new
upstream version should still be checked with your account. Release tests start
both the browser and installed launcher without Google environment overrides
and require sign-in to remain enabled. An anonymous network check also requires
Sync requests to reach Google directly rather than Brave's clients4 proxy.
These checks do not sign in to a Google account.

## Maintain the patches

Patches target **brave-core**, including its `chromium_src`, `patches`, and
`rewrite` customizations. They are applied before `pnpm run init`, which applies
the resulting Brave customizations to the matching Chromium checkout.

When upstream changes conflict, update the affected patch against the selected
version, preserve its attribution, and keep the intended order in
`patches/series`. Bump `patch_revision` for a deliberate rebuild; changing patch
or build inputs also changes the release digest. To track stable Brave, change
`upstream_channel` to `release` and update the minimum version and patch base
after porting the patches to that branch. A stable branch older than the patch
base is rejected by scheduled selection.

Change configuration and regenerate the controller workflow:

```powershell
python scripts/generate_workflow.py
python scripts/generate_workflow.py --check
python -m unittest discover -s tests -v
dotnet run --project tests/updater/Updater.Tests.csproj -p:PublishSingleFile=false -p:PublishTrimmed=false
```

Pull requests run inexpensive automation tests, native helper and installer
tests, and patch replay against the documented base. Release builds run from `main`; untrusted pull requests
cannot publish or access build credentials. Actions are pinned to commit SHAs.

## Credits and license

Brave is licensed under MPL-2.0, and Chromium and third-party components retain
their respective licenses. This repository preserves Brave's `LICENSE` and
the authorship in the exported patches. The automation was written for this
project; the linked build workflows informed the staged-build design. No code
from their JavaScript build actions was copied. See [CREDITS.md](CREDITS.md).

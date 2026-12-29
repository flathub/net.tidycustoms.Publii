# Publii Flatpak

> Publii is a desktop-based CMS for Windows, Mac and Linux that makes creating static websites fast and hassle-free, even for beginners.

A community package. The maintainer is not affiliated with TidyCustoms, so the app stays permanently unverified on Flathub, and packaging problems belong here rather than with upstream.

| Resource     | URL                                                      |
| ------------ | -------------------------------------------------------- |
| Upstream     | <https://github.com/GetPublii/Publii>                    |
| Version feed | <https://notifications.getpublii.com/updates-linux.json> |
| Screenshots  | <https://github.com/lunofe/publii-flatpak-assets>        |

## Permissions

| Permission                                                                 | Reason                                                                                                                                                                                                                                                                           |
| -------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--share=ipc`, `--socket=wayland`, `--socket=fallback-x11`, `--device=dri` | Standard GUI and GPU set                                                                                                                                                                                                                                                         |
| `--share=network`                                                          | Upload over FTP, SFTP, S3, Netlify, GitHub Pages and Google Cloud. Since 0.48 the preview is served by a local HTTP server too, which the host browser has to reach.                                                                                                             |
| `--filesystem=xdg-documents/Publii:create`                                 | Publii creates `<Documents>/Publii` in its constructor, before any window exists. Asking the user for a location at startup would mean rearranging Publii's startup sequence, which is not something this package patches. The subpath keeps the rest of Documents out of reach. |
| `--env=XCURSOR_PATH=/run/host/user-share/icons:/run/host/share/icons`      | Points Chromium at the host's icon directories. Without it the app draws a default cursor under Wayland instead of the themed one.                                                                                                                                               |

## Building and checking

### Prerequisites

All runtimes must be in the **user** installation. `flathub-build` invokes flatpak-builder with `--user`, so system-wide installs are invisible to it.

```bash
flatpak install --user flathub org.flatpak.Builder org.electronjs.Electron2.BaseApp//26.08 org.freedesktop.Sdk.Extension.node24//26.08 org.freedesktop.Platform//26.08 org.freedesktop.Sdk//26.08
```

That is everything needed to build. Changing the packaged version additionally needs `flatpak-node-generator`, which `update-publii.py` calls. Install it into a virtualenv rather than with `pip --user`, which fails wherever the distribution marks its Python as externally managed; the update workflow does the same:

```bash
python3 -m venv ~/.venv
~/.venv/bin/pip install "git+https://github.com/flatpak/flatpak-builder-tools#subdirectory=node"
export PATH="$HOME/.venv/bin:$PATH"
```

### Build

```bash
bash build.sh
```

The script runs `flathub-build` on the manifest and installs the result. Before that it clears leftover `rofiles-fuse` mounts, which otherwise make the next build fail in a way that looks like a packaging error ([L5](#l5-rofiles-fuse-fails-when-something-else-holds-the-build-directory)).

### Check

The manifest linter runs before a build, the other three afterwards. All four are silent on success and print JSON on failure, so no output is the result you want.

```bash
flatpak run --command=flatpak-builder-lint org.flatpak.Builder manifest net.tidycustoms.Publii.yml
flatpak run --command=flatpak-builder-lint org.flatpak.Builder builddir builddir
flatpak run --command=flatpak-builder-lint org.flatpak.Builder repo repo
flatpak run --command=appstreamcli org.flatpak.Builder validate --no-net net.tidycustoms.Publii.metainfo.xml
```

### Run and inspect

```bash
flatpak run net.tidycustoms.Publii
flatpak run --command=sh --devel net.tidycustoms.Publii
flatpak info --show-permissions net.tidycustoms.Publii
```

Backup your files before testing - the data folder is shared with an official deb or AppImage install. For first-run behaviour, move `~/Documents/Publii` aside rather than deleting it; an existing folder hides a whole class of bugs ([L3](#l3-a-pre-created-data-folder-breaks-the-first-run)).

### Regenerating the npm sources

Mandatory after every version change, and `update-publii.py` already does it. The commands below are only for reproducing it by hand. The run must report `Found 2 lockfiles.`: one lockfile means `--recursive` did not take effect, and the build then dies twenty minutes later with the webpack errors from [L1](#l1-the-app-install-has-to-run-before-webpack).

```bash
TAG=$(grep -oP '(?<=^\s{8}tag: ).*' net.tidycustoms.Publii.yml)
git clone --depth 1 --branch "$TAG" https://github.com/GetPublii/Publii.git /tmp/publii-src
flatpak-node-generator --recursive --electron-node-headers --output "$PWD"/generated-sources.json npm /tmp/publii-src/package-lock.json
```

## Maintenance

### Version bumps

`update-publii.py` reads Publii's version feed, resolves tag and commit, regenerates `generated-sources.json` and prepends a release entry to the metainfo. `.github/workflows/update.yml` runs it weekly and opens a pull request.

**An automated bump only changes tag, commit, sources and metainfo.** It cannot notice that a dependency changed underneath.

A few decisions behind that:

- **The version feed is the only machine-readable source.** Publii's GitHub releases carry no assets, so the feed at `notifications.getpublii.com` is what the updater has to use.
- **No `x-checker-data` on the Publii source, on purpose.** Flathub's checker could bump the tag but not regenerate the npm sources alongside it, so its pull requests would fail every time. The libsecret source does carry one - a plain archive is exactly what the checker handles well.

Three traps worth knowing:

- **The changelog gets holes.** `write_metainfo()` records only the version it bumps to, and the feed only ever carries the current version's text. Going from 0.47.9 straight to 0.48.3 therefore left users upgrading from 0.47.9 with no notes for the feature release. The entries for 0.48.0 to 0.48.2 had to be written by hand from the release blog, because upstream's GitHub releases contain nothing but a "Full Changelog" link. `appstreamcli compose` keeps the four most recent entries - those are the ones software centres show as update notes - so the list does not grow without bound.
- **A permission change is not a normal bump.** Any edit to `finish-args` sends the pull request to Flathub's permission review instead of letting it through. The automated check can reject it outright, and anything that needs a human decision takes as long as it takes.
- **The workflow owns its branch.** `peter-evans/create-pull-request` manages `update/publii-<version>` and resets it on every successful run. The workflow reads `master`, not the PR, so it keeps producing the same bump for as long as the released manifest is behind - and each successful run overwrites whatever is on that branch. While an update PR is open and unmerged, your own commits on it are therefore only safe until the next scheduled run: merge before then, or push to a branch the workflow never touches and open a separate PR.

### Runtime bumps

Check the [Electron BaseApp](https://github.com/flathub/org.electronjs.Electron2.BaseApp) **first** - which branches it has, not what is in its manifest. It does not always carry a branch for the newest freedesktop runtime, and the manifest cannot move ahead of it.

## Lessons learned

### Native modules

#### L1: The app install has to run before webpack

Publii has **two** `package.json` files with two separate `node_modules` - one at the root for the build tooling, one under `app/` for the runtime. Webpack bundles `app/src/main.js` and resolves the runtime packages from `app/node_modules`, not from the root one.

Run `npm run prod` before the app install has placed them and webpack fails with a long run of `Module not found: Can't resolve ...` errors, well over a hundred of them.

The order in the manifest is therefore fixed and must not be rearranged: root install → **app install** → `npm run prod` → `prepare-editor`.

### Sandbox and runtime

#### L2: Credential storage goes through the Secret portal, not D-Bus

Until 0.48.0 Publii used `keytar`, which goes through libsecret. The manifest built libsecret with `-Dcrypto=libgcrypt`, which makes libsecret pick the Secret portal inside a Flatpak on its own, so no permission was needed.

After the 0.48.3 bump that broke, with `Couldn't access platform storage: PermissionDenied` - and worse than it sounds. `events/site.js` returns before `fs.writeFileSync(configFile, ...)`, so the whole server settings save is aborted, not just the password, and the user is told *"Publii cannot save settings as no safe password storage software is installed."*

**What changed.** 0.48.0 replaced keytar with `@napi-rs/keyring`, a Rust binding to keyring-rs. Its `src/linux_credential_builder.rs` tries a D-Bus secret-service store and falls back to the kernel keyring. It speaks to `org.freedesktop.secrets` **directly**, not through libsecret, so libsecret's portal logic no longer applies - and no released version has a portal backend; 1.3.0, 2.1.1 and 2.1.2 are identical here. The keyutils fallback cannot work either: `add_key` returns `EPERM` inside a Flatpak while succeeding on the host, because the seccomp filter denies the kernel keyring syscalls.

**The dead end.** Granting `--talk-name=org.freedesktop.secrets` works and would have been the short way out. It is also a step backwards: secrets would move from the app-private keyring to the host one, so anyone who already has credentials stored through the portal would stop finding them, and the app would hold a key to every other secret on the session bus for the sake of its own handful. Flathub rejects the permission for that reason, automatically, and an exception was not granted. Waiting for the library instead was no option either - [keyring-rs#376](https://github.com/open-source-cooperative/keyring-rs/issues/376) asks for portal support, and nothing is merged.

**The fix.** `patches/use-secret-portal.patch` routes the wrapper through `secret-tool`, which uses libsecret, which inside a Flatpak encrypts an app-private keyring with a key from the Secret portal. No D-Bus permission at all.

Verified in the built package with no session bus policy: a missing entry yields `null`, a stored one comes back with special characters intact, the first delete yields `true` and the second `false` - the contract measured against `@napi-rs/keyring` beforehand. Secrets land in `~/.var/app/net.tidycustoms.Publii/data/keyrings/`, mode 0600, with no plaintext in the file.

**Why the manifest builds libsecret itself.** `secret-tool` ships with libsecret, and neither the Platform nor the BaseApp carries a copy built with crypto enabled - both have zero portal references. The module therefore builds its own, with `-Ddefault_library=static`: nothing is installed into `/app/lib`, so the BaseApp's libsecret is untouched and the two versions never have to be kept in sync. Ours carries `x-checker-data`, so Flathub's checker proposes new releases on its own; the build alone cannot tell whether the file backend still behaves, so run the three calls against `password-storage.js` before merging such a bump. Dropping the module as redundant would take `secret-tool` with it. The patch probes for the binary before the first call and reports a missing one through upstream's own `getLoadErrorReport()`, so the first window states the reason instead of leaving the user with a save that fails much later.

**What makes this survivable across updates.** Two nets, and they catch different failures. `check_password_storage()` in `update-publii.py` fails the version bump if `@napi-rs/keyring` turns up outside that one wrapper, or if the wrapper moves - either would route secrets past the portal with nothing visibly breaking. The patch covers the other case: rewrite the wrapper and it stops applying, which fails the build. 0.48.4 was that case. Upstream restructured the file, the check stayed silent because the library was still used in one place only, and the build caught it.

#### L3: A pre-created data folder breaks the first run

`--filesystem=xdg-documents/Publii:create` grants Publii exactly its data folder and nothing else. The `:create` token means Flatpak creates that folder if it is not there - before the app runs.

Publii, meanwhile, treats "the data folder exists" as equivalent to "the data folder is complete". That assumption holds for deb and AppImage, where nothing creates the folder in advance. Under Flatpak it is wrong on every fresh install, and the two collide: with an empty or missing `<Documents>/Publii` the app reports *"Publii cannot find your sites folder."* and exits. The folder afterwards contains `backups`, `languages`, `plugins` and `themes`, but **no `sites` and no `config`**.

That uneven damage was the clue - four of six directories appear, two do not. Reading `checkDirs()` in `app/back-end/app.js` explains exactly that distribution, and a test run against a throwaway path confirmed the first link in the chain:

1. `:create` creates the folder **before** the app starts - measured, it appears on the host
2. `checkDirs()` creates `sites`, `config` and `themes` only inside `if (!fs.existsSync(this.appDir))`
3. The folder already exists, so that entire branch is skipped
4. `backups`, `languages` and `plugins` have **their own** checks and appear anyway; `themes` is self-healed by `checkThemes()`
5. `loadSites()` finds no `sites/` → error dialog → `app.quit()`

There is a **quiet second half**: without `config/`, the `fs.writeFileSync(this.appConfigPath, ...)` call also fails, with `ENOENT`. `hasPermissionsErrors()` only knows `EACCES` and `EPERM`, returns `false`, and `loadConfig()` reports success regardless. Settings therefore never survived a restart - silently.

`create-missing-data-dirs.patch` adds two per-directory checks for `sites` and `config`, worded like the ones upstream already has for `backups`, `languages` and `plugins`. `themes` is left alone because `checkThemes()` handles it. Nothing about the bug is Flatpak-specific: any install that finds the folder present but empty hits it.

**Why not in the launcher script.** A `mkdir -p` there would be the obvious move, but inside the sandbox **neither** `XDG_DOCUMENTS_DIR` is set **nor** is `~/.config/user-dirs.dirs` visible, both measured. The script cannot resolve the documents path; Electron can.

### Build infrastructure

#### L4: electron-builder verifies its cache online

`generated-sources.json` carries the Electron zip and `flatpak-node-generator` places it exactly where `@electron/get` looks for it. The build sandbox has no network. Nevertheless the build died during packaging with `getaddrinfo EAI_AGAIN github.com`, on every architecture, while everything before it succeeded - including `skipped dependencies rebuild reason=npmRebuild is set to false`.

Re-running only that step in a reconstructed sandbox with `DEBUG='*'` showed what happens:

```
@electron/get:index Checking the cache for electron-v43.8.7-linux-x64.zip
@electron/get:index Cache hit
@electron/get:index Downloading .../SHASUMS256.txt to /tmp/...
@electron/get:index Artifact in cache didn't match checksums RequestError: getaddrinfo EAI_AGAIN
@electron/get:index Downloading .../electron-v43.8.7-linux-x64.zip
```

The cache is found - and then discarded. `@electron/get` downloads `SHASUMS256.txt` to verify the cached artifact, that download fails offline, the failure is reported as *"Artifact in cache didn't match checksums"*, and it falls through to re-downloading the zip.

`--config.electronDownload.isVerifyChecksum=false` settles it, and nothing is lost: flatpak-builder already verifies the same zip against the `sha256` pinned in `generated-sources.json` before it ever reaches the cache, which is the stronger guarantee because it is in the manifest and reviewed.

**A second landmine in the same area. It has never fired here** - the `--dir` build does not ask for the tool - but it sits close enough to be worth knowing: electron-builder 26.x no longer ships its `7za` as an npm package but downloads a toolset from `github.com/electron-userland/electron-builder-binaries` at packaging time. If a future version does ask for it, there are two ways out without patching - point `ELECTRON_BUILDER_7ZIP_PATH` at an existing binary, or place the release tarball at `$ELECTRON_BUILDER_CACHE/<releaseName>/<filename>`, which `downloadBuilderToolset()` checks before touching the network.

#### L5: rofiles-fuse fails when something else holds the build directory

`flatpak-builder` places a `rofiles-fuse` mount over the build directory for each module and unmounts it again between modules. When that goes wrong it shows up in three forms:

- **Busy** - `failed to unmount ...: Device or resource busy`, then `Permission denied` on the next mount and `Failure spawning rofiles-fuse`
- **Hard** - the same spawn failure on the very first module
- **Quiet**, under WSL2 only - `Error: Command 'publii' not found` in the finish phase, even though `/app/bin/publii` is there and correct

`mount | grep rofiles` and `ls .flatpak-builder/rofiles/` tell the cases apart - a live stale mount, versus a leftover directory nothing holds any more.

There are two unrelated causes. The first has nothing to do with WSL and can happen on any system: anything holding a file inside the build tree - an editor, an indexer, a shell sitting in it - makes the unmount fail, and the leftover mount point then blocks the next module. The second is FUSE under WSL2, which stops serving files from the third mount within a run onwards; that is the quiet form, and it is reproducible from that mount on.

The quiet form is worth keeping in mind beyond this package. When upstream tried to build a Flatpak of Publii themselves they reported "strange issues with output files" and suspected WSL, which is what this looks like from the outside.

Keep nothing open inside the build tree while building, and clear stale mounts before every run - `build.sh` does the latter. A run that died this way recovers by removing `.flatpak-builder/rofiles/` and building again. In an emergency `NO_ROFILES=1` bypasses the mechanism entirely.

> `--disable-rofiles-fuse` is a WSL workaround and does **not** belong in the manifest. rofiles-fuse prevents a build step from overwriting already installed files, and it works correctly on Flathub's infrastructure.

## Quirks

### Native modules

`--config.npmRebuild=false` leaves every native module exactly as npm built it against the SDK node, so a module only loads under Electron if it uses N-API. Before accepting a new native dependency, `dlopen` it under Electron rather than trusting a `require`: `cpu-features`, pulled in by `ssh2`, fails that test today and is harmless only because `ssh2` wraps its require in a try/catch.

Nor is there one npm setting that suits every module. These three are left out of the manifest on purpose:

| Setting                                  | What happens                                                                                                                                                                                                                                                                                                                                                                 |
| ---------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `npm_config_nodedir`                     | defeats node-gyp's devdir lookup -> `gyp: .../common.gypi not found`. The generator puts both header sets into the cache that node-gyp finds by itself through `XDG_CACHE_HOME`. The entry for the SDK node is created **dynamically**: `generated-sources.json` contains a script that reads `node --version` at build time, so a node change in the SDK does not break it. |
| `npm_config_target` / `runtime=electron` | Electron's `node.h` demands Electron's own `config.gypi` while node-gyp generates its own -> `#error "It looks like you are building this native module without using the right config.gypi..."`. Affects V8-based modules only; N-API modules never notice.                                                                                                                 |
| `npm_config_build_from_source`           | forces `sharp` to compile itself too, for which the libvips headers are missing -> `fatal error: vips/vips8: No such file or directory`. `sharp` has to use the prebuilt `@img/sharp-linux-x64` packages from the lockfile.                                                                                                                                                  |

### Tools

| Quirk                                               | How it shows up                                                                                                              |
| --------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| Runtimes must be in the **user** installation       | `flathub-build` passes `--user`; system-wide runtimes are invisible to it.                                                   |
| Use `flathub-build`, not `flatpak-builder` directly | Only the wrapper sets `FLATPAK_BINARY` and `FLATPAK_USER_DIR`. Called directly: `error: No remote refs found for 'flathub'`. |
| `--force-clean` does not clear the stage cache      | It wipes `builddir`, but `.flatpak-builder/` survives. A "clean" build is not necessarily clean.                             |
| `./node_modules/.bin/electron-builder`, not `npx`   | `npx` may try to contact the registry; the build is offline.                                                                 |
| `mkdir -p app/dist/css` before `prepare-editor`     | Belt and braces. The directory is not in the repository, and since 0.48 `prepare-editor-css.js` creates it itself.           |
| Do not build under `/tmp`                           | `org.flatpak.Builder` has a private `/tmp` and will not find manifest files placed there.                                    |

### The three patches

| File | What it does |
|---|---|
| `patches/create-missing-data-dirs.patch` | Creates `sites/` and `config/` when the data folder already exists -> [L3](#l3-a-pre-created-data-folder-breaks-the-first-run) |
| `patches/use-secret-portal.patch` | Routes credential storage through `secret-tool` -> [L2](#l2-credential-storage-goes-through-the-secret-portal-not-d-bus) |
| `patches/redirect-issue-reports.patch` | Points the in-app "Report an Issue" entries at this repository |

The first two are load-bearing: without them the app does not start on a fresh install, and server settings cannot be saved. All three fail the build loudly if they stop applying.

### Issue reports are pointed at this repository

`redirect-issue-reports.patch` rewrites both in-app entry points labelled "Report an Issue" - the Help menu item and the one in the top bar, which upstream points at Discussions rather than Issues - to this packaging repository, and the metainfo's `bugtracker` URL does the same for the button on flathub.org. Upstream does not maintain this Flatpak, so packaging problems should reach the packager first.

The "Community" and "GitHub Repository" links are deliberately left pointing upstream: those are not bug report paths, and users should not be cut off from the upstream community.

The patch touches a Vue component, and upstream reorganises those from time to time. If it stops applying the build fails loudly, which is the acceptable failure mode.

### Publii's afterPack hook is replaced

`build/scripts/afterPack.js` runs `chmod 4755` on `chrome-sandbox`. That is unnecessary inside the build sandbox - zypak does the sandboxing, and the file is deleted afterwards anyway. The manifest overrides the hook with an `inline` source.

---

## Diagnostic traps

Measurements that looked conclusive and were not. Each one cost at least half a day.

| Trap                                             | What it suggests                                                                                                                                    | What settles it                                                                                                                      |
| ------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| `require(...)` as an ABI test                    | Success - a JS wrapper often loads its addon lazily, so the require proves nothing.                                                                 | `process.dlopen` or a real query. A V8-ABI addon then fails at load with `undefined symbol: _ZN2v8...`.                              |
| Measuring a build artifact instead of the source | That the library cannot do it. `strings libsecret-1.so.0` found no portal code, but that was a consequence of the build option **we** had passed.   | Reading the source. `meson.build` showed the backend is compiled only when crypto is enabled.                                        |
| A cache hit means the file is used               | The artifact is present and the path is right, so the tool must be using it.                                                                        | `DEBUG='*'` on the failing step, which prints every lookup and every download the tool attempts.                                     |
| Checking sandbox symlinks from the host          | That the link is broken - `flatpak-node/cache/node-gyp/<node-version>/` points at `/usr/lib/sdk/node24`, which does not exist outside.              | Resolving it inside: `flatpak build builddir ls ...`.                                                                                |
| A green test build on Flathub                    | That the app works. The bot only builds it.                                                                                                         | Installing the build from the testing repository the bot links, and using it.                                                        |
| A green build on one architecture                | That the other one builds too.                                                                                                                      | Checking which jobs actually ran. The matrix stops at the first failure, so one architecture can be cancelled before it ever starts. |
| Reading `$?` after a pipe                        | The exit status of the command you care about. It is the last element's, so `cmd | head` reports `head`. A probe built on it can invert the result. | Running the command on its own. `secret-tool` turned out to exit 2 for every usage-style invocation, never 0.                        |
| "Works on my machine"                            | That a fresh install works. The app had already run there, so its data folder was populated.                                                        | A run with `<Documents>/Publii` moved aside.                                                                                         |

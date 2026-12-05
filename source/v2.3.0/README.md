# Reactive Cockpit 2.3.0 — source review guide

This snapshot contains 72 released text files, unchanged from the 5 December 2026
assembly: all Python, PowerShell and batch/command scripts, the graph schema,
and default application settings selected from its manifest.

## Source versus playable package

`Reactive Cockpit Files/` retains the release's directory layout. Mission graphs, chapter/location catalogues, story-containing tests, audio, pictures,
bundled EDHM themes/caches, story-reward theme captures and player-data directories
are omitted here. Obtain those resources from the complete release to run the app.
No player logs, journal files, personal save games or credentials are included.
This is source for inspection, not a standalone media-complete installer.

No new license is granted by this source publication. Existing notices and rights
in the code, story, audio, artwork and third-party material remain unchanged.
Do not describe this snapshot as OSI-licensed open-source software.

## Useful entry points

Paths below are relative to `Reactive Cockpit Files/`.

| Area | Files to inspect |
|---|---|
| Launcher UI, update check and dependency downloads | `REACTIVE_COCKPIT_LAUNCHER.ps1` |
| Launcher actions and configuration | `reactive_launcher_backend.py` |
| Python discovery/startup | `RUN_WITH_PYTHON.ps1`, `.bat` and `.cmd` entry points |
| Package installation and updating | `PRIVATE_TEST_TOOLS.py`, `UPDATE_REACTIVE_COCKPIT.ps1` |
| Cockpit controller and Elite journal processing | `reactive_cockpit.py` |
| Custom cockpit workshop and story reward | `rc_custom_cockpits.py`, `rc_story_cockpits.py` |
| Story process supervision | `Story Platform/story_platform/supervisor.py` |
| Graph execution and saved progress | `Story Platform/story_platform/runner.py`, `engine.py` |
| Physical wind and keybindings | `Story Platform/story_platform/wind_input.py`, `wind_bindings.py` |
| Story shortcut detection | `Story Platform/story_platform/control_adapter.py` |
| Audio, clipboard and presentation | `Story Platform/story_platform/presentation_adapter.py` |
| Objectives, locations and volume preferences | `Story Platform/story_platform/player_reader.py`, `mission_locations.py`, `reader_settings.py` |

## What the software accesses

- Reads Elite journal/status data to determine location, ship state and story events.
- Reads and writes EDHM configuration/theme and ship assignment files for cockpit effects.
- Reads Elite bindings; the launcher can write proposed secondary bindings after
  confirmation, with backups. These controls are used for wind and story movement.
- Polls configured shortcuts and sends Windows keyboard input for physical effects.
  Review the input workers and their gates if this behavior is a concern.
- Writes local settings, logs, mission state, chapter/location unlocks, cached themes
  and custom cockpit designs. Story destinations can be copied to the clipboard.
- Starts local Python/PowerShell worker processes for presentation and controls.
- The launcher fetches the configured GitHub update manifest and package. Its EDHM
  setup queries the BlueMystical/EDHM_UI release API and can download that installer.
  Python setup opens python.org. Authored links may open external website pages.

This is a guide to inspection, not an assertion that the software has had an
independent security audit. Inspect the exact version you intend to run.

## Verify the published source against the complete release

Expected complete ZIP filename: `VRFlorian_Reactive_Cockpit_V2.3.0_COMPLETE.zip`

SHA-256: `1b2e7a240e733e3e69f842517aa7e092d0323d6e2e309a7290535a7ad1bb5480`

Size: `1564796833` bytes.

`SOURCE_SHA256.json` lists the SHA-256 of every released file in this snapshot.
Run the review helper (Python 3.10+):

```console
python verify_source.py "path/to/VRFlorian_Reactive_Cockpit_V2.3.0_COMPLETE.zip"
```

It checks the ZIP size/hash, each included source file against the ZIP, and the
local source snapshot against the same recorded hashes. It never starts the app.
The helper and this guide are review additions, not application files in the release.

## Run and test

For normal play use the installer and launcher from the complete download.
To test source changes, use a separate extracted copy of the complete package,
retain its resource folders and overlay the source tree there. Windows, Python,
Elite Dangerous and EDHM are needed for actual integration testing. A source change
invalidates the original package hashes; do not represent modified files as the
unchanged published release.

The released tests are not included in this inspection snapshot because some contain
creative story text. The application code is unchanged; this publication adds no
new security audit or assurance about behavior on every player installation.

## Archive history

The original v2.3.0 tag points to the distribution-only repository that existed
when the release was published. It was not rewritten. Main-branch source archives
now include this explicit versioned snapshot. Future releases should tag their
matching source as part of the release process.

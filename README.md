# VRFlorian Reactive Cockpit & Story Mode ON

Reactive cockpit themes and optional story missions for Elite Dangerous.
Current launcher update: **2.3.0**, including Mission III, chapter replay,
the cockpit workshop, Mission Locations and reader volume controls.

## Inspect the source

**[Browse the 2.3.0 source](source/v2.3.0/)** — Python, PowerShell, batch scripts,
Story Platform and default configuration.

**[Source review guide](source/v2.3.0/README.md)** explains entry points, local file
access, keyboard input, network downloads and how to compare files with the release.
The code is provided for inspection; this publication does not add an open-source
license or change existing permissions/notices for code or creative assets.

### Why the older “Source code (zip)” looked incomplete

Previously this repository mainly held release notes and packaged downloads.
GitHub's automatic source archives contained that repository snapshot, not the
application scripts inside our installer. That was confusing. The application
source is now directly browsable under `source/v2.3.0`.

The existing `v2.3.0` release tag has deliberately not been moved. Its automatic
source ZIP still represents the old repository snapshot. To download the code,
use **Code → Download ZIP on the main branch**, or browse the source link above.
That archive includes this source snapshot but is not a ready-to-play installer.
The playable release ZIP and launcher update feed are unchanged.

## Download and install

[Download the original clean installer](https://github.com/florianRooz/VRFlorian-Reactive-Cockpit-Story-Mode-on/releases/download/v2.2.1/RC-2.2.1.zip)

1. Extract the ZIP; do not run it from inside the archive.
2. Double-click `START VRFLORIAN REACTIVE COCKPIT.bat`.
3. Follow the Python and EDHM setup instructions, then use **CHECK FOR UPDATES**
   to install **2.3.0** before starting the new missions.
4. Install a cockpit on a ship, keep EDHM UI closed, and click **ACTIVATE**.

[2.3.0 release and complete package](https://github.com/florianRooz/VRFlorian-Reactive-Cockpit-Story-Mode-on/releases/tag/v2.3.0)

The complete package is about 1.56 GB and includes story media and theme resources.
Its scripts are also present as readable files; it is not just a compiled executable.

## Story Mode and movement controls

Story Mode ON includes Living World and Missions I, II and III. Choose the active
mission in Story Mode Options. Mission III chapter replay points unlock through
progress. The reader shows objectives, known destinations and remembered volume controls.

Story wind and movement effects simulate physical forces by sending movement-key
inputs. Secondary means the second key assignment slot, **not Alt+key**.
Existing supported letters, digits and numpad digits can be used; missing assignments
can receive suggested keys. Close Elite before applying changes; profiles are backed
up. Primary bindings are retained. For manual setup, assign and Apply in Elite,
close Elite, then Read Again and confirm in the launcher. Skip disables physical
movement effects; story audio and objectives remain available.

## Updates and support

The updater checks package size and SHA-256 before installation and preserves
player configuration and progress. Those checks detect a mismatched download;
they are not an independent security audit or a code-signing certificate.

- Website: https://florianrooz.nl
- Discord: https://discord.gg/qgqYeZ84dE
- YouTube: https://www.youtube.com/@VRFlorian

Elite Dangerous is a trademark of Frontier Developments. This is an independent fan project.

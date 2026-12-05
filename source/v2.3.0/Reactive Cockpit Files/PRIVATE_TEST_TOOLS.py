"""Release assembly and backed-up installation. Python 3.10+."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
MANIFEST = 'PRIVATE_TEST_MANIFEST.json'
PROTECTED = {'reactive_cockpit_config.json', 'Story Platform/platform_config.json',
             'Story Platform/wind_settings.json', 'Story Platform/reader_settings.json', 'wind_settings.json'}


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''): h.update(block)
    return h.hexdigest()


def entries():
    manifest = json.loads((ROOT / MANIFEST).read_text(encoding='utf-8'))
    for name, expected in manifest['files'].items():
        p = (ROOT / name).resolve()
        if not p.is_relative_to(ROOT) or not p.is_file() or digest(p) != expected:
            raise ValueError('Package file missing or modified: ' + name)
    return list(manifest['files']) + [MANIFEST]


def install(destination):
    destination = destination.resolve()
    if destination == ROOT or destination.is_relative_to(ROOT) or ROOT.is_relative_to(destination):
        raise ValueError('Choose a separate destination, not this extracted package or its parent.')
    names = entries()
    if destination.exists() and any(destination.iterdir()) and not (destination/'reactive_cockpit.py').is_file():
        raise ValueError('Choose the existing Reactive Cockpit folder, or an empty folder.')
    # Preflight the entire target before writing. Never follow directory links.
    for name in names:
        target = destination / name
        if not target.resolve().is_relative_to(destination):
            raise ValueError('Destination contains a link outside its folder: ' + name)
    old_world = destination/'Story Platform/stories/yggdrasil/graph.json'
    reset_world = False
    if old_world.is_file():
        reset_world = len(json.loads(old_world.read_text(encoding='utf-8-sig')).get('nodes', [])) > 2
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')
    backup = destination/'private_test_backups'/stamp
    backup.mkdir(parents=True)
    changed = []
    removed = []
    try:
        for name in names:
            target = destination/name
            if target.exists() and (name in PROTECTED or name.startswith('user_data/') or '/runtime/' in name or '/logs/' in name):
                continue
            saved = backup/name
            existed = target.exists()
            if existed:
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, saved)
            changed.append((target, saved, existed))
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT/name, target)
        if reset_world:
            # Old development Mission III lived under Yggdrasil. Retain it in backup,
            # but do not feed that save into the restored locations-only graph.
            prefixes = ('state', 'environment_state', 'navigation_state', 'time_gate_state',
                        'scan_state', 'developer_session', 'wind_cycles')
            for prefix in prefixes:
                target = destination/'Story Platform/runtime'/f'{prefix}_yggdrasil.json'
                if target.is_file():
                    saved = backup/target.relative_to(destination)
                    saved.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(target, saved)
                    removed.append((target, saved))
                    target.unlink()
    except Exception:
        for target, saved in removed: shutil.copy2(saved, target)
        for target, saved, existed in reversed(changed):
            if existed: shutil.copy2(saved, target)
            elif target.exists(): target.unlink()
        raise
    print('Reactive Cockpit installed. Settings, custom cockpits and other mission saves retained.')
    print('Previous overwritten files and any old Yggdrasil development save: ' + str(backup))
    print('Open the launcher in: ' + str(destination))
    print('Run CHECK_MEDIA.cmd there before enabling Story Mode.')


def assemble(assets, output):
    names = entries()
    assets = assets.resolve()
    if not assets.is_dir(): raise ValueError('Select your complete story_assets folder.')
    import CHECK_MEDIA
    _, required, bundled, _ = CHECK_MEDIA.inventory()
    missing = [n for n in sorted(required) if not (assets/n).is_file() or (assets/n).stat().st_size == 0]
    if missing: raise ValueError('Missing/empty audio files:\n' + '\n'.join(missing))
    # Generic scanner-toggle feedback is optional; graph-authored audio is not.
    required = set(required)
    for name in CHECK_MEDIA.optional_feedback_assets():
        path = (assets/name).resolve()
        if path.is_relative_to(assets) and path.is_file() and path.stat().st_size:
            required.add(name)
    output = output.resolve()
    if output.exists(): raise ValueError('Output already exists; choose a new ZIP filename.')
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT/MANIFEST).read_text(encoding='utf-8'))
    for name in sorted(required):
        path = (assets/name).resolve()
        if not path.is_relative_to(assets): raise ValueError('Invalid media path: '+name)
        manifest['files']['Story Platform/story_assets/'+name] = digest(path)
    try:
        with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for name in names:
                if name != MANIFEST: z.write(ROOT/name, 'Reactive Cockpit Files/'+name)
            for name in sorted(required):
                z.write(assets/name, 'Reactive Cockpit Files/Story Platform/story_assets/'+name)
            z.writestr('Reactive Cockpit Files/'+MANIFEST, json.dumps(manifest,indent=2))
    except Exception:
        output.unlink(missing_ok=True)
        output.with_suffix('.building.zip').unlink(missing_ok=True)
        raise
    feed = {
        'schema': 'reactive-cockpit.update-manifest.v1', 'product': 'VRFlorian Reactive Cockpit',
        'channel': 'open-test', 'version': '2.3.0',
        'notes': 'Mission III, the cockpit workshop, chapter replay and reader controls are ready. Update now?',
        'package_url': 'https://github.com/florianRooz/VRFlorian-Reactive-Cockpit-Story-Mode-on/releases/download/v2.3.0/' + output.name,
        'sha256': digest(output), 'size_bytes': output.stat().st_size,
    }
    feed_path = output.with_suffix('.manifest.json')
    feed_path.write_text(json.dumps(feed, indent=2) + '\n', encoding='utf-8')
    print('READY TO SHARE: '+str(output))
    print('UPDATE FEED (send this small file to Arthur after upload): '+str(feed_path))


def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    i=sub.add_parser('install');i.add_argument('destination',type=Path)
    a=sub.add_parser('assemble');a.add_argument('assets',type=Path);a.add_argument('output',type=Path)
    args=p.parse_args()
    if args.command=='install': install(args.destination)
    else: assemble(args.assets,args.output)

if __name__=='__main__':
    try: main()
    except Exception as exc: print('STOPPED: '+str(exc),file=sys.stderr);sys.exit(1)

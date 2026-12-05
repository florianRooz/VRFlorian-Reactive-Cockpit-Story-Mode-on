"""One-shot story cockpit rewards, consumed by the normal cockpit controller."""
import json
import shutil
import tempfile
import time
from pathlib import Path

DELOREAN_ID = 'custom_f9fb8ff5c9a74e4994c55ba4fade7238'


class StoryCockpitRewards:
    def __init__(self, rc, runtime):
        self.rc, self.runtime = rc, runtime
        self.inbox = rc.APP_DIR / 'runtime' / 'story_cockpit_requests'
        self.config_stamp = None

    def grant(self, package):
        if package != 'delorean':
            raise ValueError('Unknown story cockpit reward')
        rc, runtime = self.rc, self.runtime
        if not runtime.in_main_ship or runtime.in_srv or runtime.in_fighter or getattr(runtime, 'on_foot', False):
            raise ValueError('Story cockpit assignment requires the main ship')
        runtime.refresh_shipyard_if_changed()
        entry = runtime.match_current_ship()
        if entry is None:
            raise ValueError('Cannot uniquely match the current ship in EDHM Shipyard')
        builder = rc._custom_cockpits
        target = builder.project(DELOREAN_ID)
        source = target if target.exists() else rc.APP_DIR / 'bundled_story_cockpits' / 'delorean'
        meta = builder.meta(source)
        for slot in builder.SLOTS:
            if slot not in meta['slots']:
                raise ValueError('Incomplete DeLorean cockpit: ' + slot)
            for filename in ('Advanced.ini', rc.SIGNAL_FILE):
                if not (source / slot / filename).is_file():
                    raise ValueError('Missing DeLorean capture: ' + slot + '/' + filename)
        if not target.exists():
            builder.ROOT.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=builder.ROOT) as temporary:
                staged = Path(temporary) / 'cockpit'
                shutil.copytree(source, staged)
                staged.rename(target)
        # Publishing the saved cockpit is its permanent unlock. Existing user
        # edits are retained; replay reassigns it without replacing their files.
        rc.COCKPIT_PACKAGES.update(builder.packages())
        cockpit = rc.COCKPIT_PACKAGES[DELOREAN_ID]
        themes_path = runtime.shipyard_path.parent / 'ODYSS' / 'Themes'
        themes_path.mkdir(parents=True, exist_ok=True)
        for theme in rc.package_authored_themes(cockpit):
            builder.install_library(themes_path, theme)
        selector = rc.ship_selector_from_entry(entry)
        rc.backup_and_assign_base_to_ship(runtime.shipyard_path, selector, cockpit['base_theme'])
        cfg = rc.load_config()
        rc.upsert_assignment(cfg, DELOREAN_ID, selector)
        rc.save_config(cfg)
        runtime.cfg = cfg
        runtime.shipyard = rc.load_shipyard(runtime.shipyard_path)
        runtime.matched_entry = None
        runtime.match_attempted_for = None
        runtime.applied_key = None
        print('[STORY COCKPIT] DeLorean unlocked and assigned to the current ship.', flush=True)

    def poll(self):
        # Honour subsequent ordinary launcher assignments without enforcing
        # the story reward again or requiring a controller restart.
        try:
            stamp = self.rc.CONFIG_FILE.stat().st_mtime_ns
            if stamp != self.config_stamp:
                cfg = self.rc.load_config()
                if cfg.get('cockpit_assignments') != self.runtime.cfg.get('cockpit_assignments'):
                    self.rc.COCKPIT_PACKAGES.update(self.rc._custom_cockpits.packages())
                    self.runtime.cfg = cfg
                    self.runtime.applied_key = None
                self.config_stamp = stamp
        except OSError:
            pass
        for path in sorted(self.inbox.glob('*.json')):
            try:
                request = json.loads(path.read_text(encoding='utf-8'))
                if time.time() > float(request['expires_at']):
                    continue
                if request.get('action') != 'unlock_and_assign':
                    raise ValueError('Unknown story cockpit action')
                self.grant(request.get('package'))
            except Exception as exc:
                print('[STORY COCKPIT] Assignment failed: ' + str(exc), flush=True)
            finally:
                # Never keep enforcing a reward after this one invocation.
                path.unlink(missing_ok=True)

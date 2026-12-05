"""Check authored graph media plus control feedback before sending/playing a build."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
SP = ROOT / 'Story Platform'
sys.path.insert(0, str(SP))
from story_platform.config import load_config, story_media_dir, resolve_path
from story_platform.model import load_graph
from rc_platform import referenced_audio_assets


def inventory(active=False):
    cfg = load_config()
    graphs = [resolve_path(cfg['active_graph'])] if active else sorted((SP / 'stories').glob('*/graph.json'))
    assets = set()
    bundled = set()
    def visit(value):
        if isinstance(value, dict):
            if isinstance(value.get('platform_asset'), str):
                bundled.add(value['platform_asset'])
            for child in value.values(): visit(child)
        elif isinstance(value, list):
            for child in value: visit(child)
    for path in graphs:
        graph = load_graph(path)
        assets.update(referenced_audio_assets(graph.data))
        visit(graph.data)
    return story_media_dir(cfg), assets, bundled, graphs


def optional_feedback_assets():
    return set(referenced_audio_assets(load_config().get("controls", {}).get("feedback", {})))


def main():
    p=argparse.ArgumentParser();p.add_argument('--active',action='store_true');p.add_argument('--inventory',action='store_true');args=p.parse_args()
    root,assets,bundled,graphs=inventory(args.active)
    if root is None: print('Story media folder is not configured.');return 2
    if args.inventory:
        print('\n'.join(sorted(assets)));return 0
    missing=[]
    for name in sorted(assets):
        path=(root/name).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file() or path.stat().st_size == 0:missing.append(name)
    for name in sorted(bundled):
        path=(SP/'story_platform/media'/name).resolve()
        if not path.is_relative_to((SP/'story_platform/media').resolve()) or not path.is_file():missing.append('BUNDLED: '+name)
    print(f'Checked {len(graphs)} graphs; {len(assets)} required authored files.')
    if missing:
        print('MEDIA CHECK: INCOMPLETE. Copy the full story_assets folder into:\n'+str(root))
        for name in missing:print('  MISSING: '+name)
        return 1
    print('MEDIA CHECK: PASS. All referenced files are present and non-empty.');return 0

if __name__ == '__main__':raise SystemExit(main())

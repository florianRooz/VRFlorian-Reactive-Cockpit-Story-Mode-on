"""Player-owned cockpit snapshots. Saving never writes to live EDHM or Shipyard."""
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

ROOT = Path(__file__).resolve().parent / 'user_data' / 'custom_cockpits'
ORANGE = 'Classic Elite Reactive Cockpit Base'
ID = r'custom_[0-9a-f]{32}'
SLOTS = ('base','combat','deep_danger','critical','stealth','docking','scoop','supercruise')

def project(key, draft=False):
    if not re.fullmatch(ID, key): raise ValueError('Invalid cockpit ID.')
    return (ROOT / '.drafts' if draft else ROOT) / key

def meta(path):
    return json.loads((path / 'cockpit.json').read_text(encoding='utf-8'))

def write(path, obj):
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    try: os.replace(f.name,path)
    finally: Path(f.name).unlink(missing_ok=True)

def designs():
    for path in sorted(ROOT.glob('custom_*/cockpit.json')):
        try:
            key=path.parent.name
            m=meta(project(key))
            if isinstance(m['name'],str) and isinstance(m['slots'],dict): yield key,m
        except (OSError, ValueError, KeyError,TypeError): continue

def alias(key, slot): return 'RCB-'+key[7:]+'-'+slot

def snapshot(name):
    m=re.fullmatch(r'RCB-([0-9a-f]{32})-([a-z_]+)',name or '')
    if not m or m[2] not in SLOTS: return None
    p=project('custom_'+m[1])/m[2]
    return p if (p/'ThemeSettings.json').is_file() else None

def packages():
    return {k:dict(display_name=m['name'],intended_ship_type='Any ship',
                   base_theme=alias(k,'base') if 'base' in m['slots'] else ORANGE,
                   theme_names={s:alias(k,s) if s in m['slots'] else None for s in SLOTS[1:]},
                   slot_suggestions={},custom=True) for k,m in designs()}

def capture(rc,key,slot,folder=None):
    p=project(key,True)
    if slot not in SLOTS or project(key).exists(): raise ValueError('Invalid or already saved cockpit.')
    if folder: live=Path(folder)
    else:
        cfg=rc.load_config()
        configured=Path(cfg.get('edhm_ini') or '.')
        if rc.valid_edhm_ini(configured): live=configured
        else:
            candidates=[c for c in rc.edhm_candidates(cfg) if rc.valid_edhm_ini(c)]
            if len(candidates)!=1: raise ValueError('Choose the active EDHM-ini folder, then save the slot again.')
            live=candidates[0]
    if not rc.valid_edhm_ini(live): raise ValueError('Choose the live EDHM-ini folder containing ThemeSettings.json.')
    def read():
        return {n:(live/n).read_bytes() for n in [rc.SIGNAL_FILE,*rc.CORE_FILES] if (live/n).is_file()}
    data=read()
    if data!=read(): raise ValueError('EDHM is still applying the theme. Try Save again.')
    if not data.get('Advanced.ini') or not data.get(rc.SIGNAL_FILE): raise ValueError('Incomplete EDHM theme. Apply it in EDHM first.')
    signal=json.loads(data[rc.SIGNAL_FILE].decode('utf-8-sig'))
    if not isinstance(signal,dict): raise ValueError('Invalid EDHM theme settings.')
    credits=signal.setdefault('credits',{})
    label=credits.get('theme') or signal.get('ThemeName') or 'Current EDHM theme'
    credits['theme']=alias(key,slot)
    for field in ('theme','ThemeName'):
        if field in signal: signal[field]=alias(key,slot)
    data[rc.SIGNAL_FILE]=json.dumps(signal,ensure_ascii=False,indent=2).encode('utf-8')
    p.mkdir(parents=True,exist_ok=True)
    m=meta(p) if (p/'cockpit.json').exists() else {'slots':{}}
    rev=Path(tempfile.mkdtemp(prefix='capture-',dir=p))
    for n,content in data.items(): (rev/n).write_bytes(content)
    old=m['slots'].get(slot,{})
    m['slots'][slot]={'rev':rev.name,'source':str(label)}
    write(p/'cockpit.json',m)
    if old.get('rev'): shutil.rmtree(p/old['rev'],ignore_errors=True)
    return {'label':label,'folder':str(live)}

def listed():
    rows=dict(designs())
    prior={m.get('replaces') for m in rows.values()}
    return [(k,m) for k,m in rows.items() if k not in prior]

def edit(key, source):
    old=project(source); draft=project(key,True)
    if key==source or project(key).exists() or draft.exists() or source not in dict(listed()):
        raise ValueError('Please reopen the current design from the cockpit list.')
    m=meta(old)
    draft.mkdir(parents=True)
    try:
        rows={}
        for slot,label in m['slots'].items():
            if slot not in SLOTS: raise ValueError('Unknown slot.')
            rev='capture-'+slot
            out=draft/rev
            shutil.copytree(old/slot,out)
            sig=out/'ThemeSettings.json'
            settings=json.loads(sig.read_text(encoding='utf-8-sig'))
            settings['credits']['theme']=alias(key,slot)
            for field in ('theme','ThemeName'):
                if field in settings: settings[field]=alias(key,slot)
            write(sig,settings)
            rows[slot]={'rev':rev,'source':label}
        write(draft/'cockpit.json',{'slots':rows,'replaces':source})
        return {'name':m['name'],'slots':m['slots']}
    except Exception:
        shutil.rmtree(draft,ignore_errors=True)
        raise

def finish(key,name):
    dest=project(key);draft=project(key,True)
    name=name.strip()
    if not name or len(name)>60 or not name.isprintable(): raise ValueError('Use a cockpit name of 1 to 60 printable characters.')
    ROOT.mkdir(parents=True,exist_ok=True)
    m=meta(draft) if (draft/'cockpit.json').is_file() else {'slots':{}}
    source=m.get('replaces')
    visible=dict(listed())
    if source and source not in visible: raise ValueError('This design has changed. Open the latest version and try again.')
    if dest.exists() or any(name.casefold()==v['name'].casefold() for k,v in visible.items() if k!=source):
        raise ValueError('A cockpit with that name already exists.')
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        stage=Path(tmp)/'ready';stage.mkdir()
        for s,entry in m['slots'].items():
            if s not in SLOTS: raise ValueError('Unknown slot.')
            shutil.copytree(draft/entry['rev'],stage/s)
        write(stage/'cockpit.json',{'name':name,'replaces':source,'slots':{s:v['source'] for s,v in m['slots'].items()}})
        stage.rename(dest)
    shutil.rmtree(draft,ignore_errors=True)
    return {'name':name}

def install_library(themes_root, theme):
    src=snapshot(theme)
    if not src: raise ValueError('Captured theme is missing: '+theme)
    target=themes_root/theme
    if target.exists():
        if not (target/'ThemeSettings.json').is_file(): raise ValueError('Incomplete EDHM library entry: '+theme)
        return
    with tempfile.TemporaryDirectory(dir=themes_root) as tmp:
        p=Path(tmp)/'theme';p.mkdir()
        shutil.copyfile(src/'ThemeSettings.json',p/'ThemeSettings.json')
        p.rename(target)

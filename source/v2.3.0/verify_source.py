"""Read-only comparison of this source snapshot with the published 2.3.0 ZIP."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    root = Path(__file__).resolve().parent
    manifest = json.loads((root / 'SOURCE_SHA256.json').read_text(encoding='utf-8'))
    if len(sys.argv) != 2:
        raise ValueError('Usage: python verify_source.py path/to/complete.zip')
    package = Path(sys.argv[1])
    if package.stat().st_size != manifest['package_size_bytes'] or digest(package) != manifest['package_sha256']:
        raise ValueError('Complete ZIP size/hash does not match the published release.')
    with zipfile.ZipFile(package) as archive:
        for name, expected in manifest['files'].items():
            member = 'Reactive Cockpit Files/' + name
            if hashlib.sha256(archive.read(member)).hexdigest() != expected:
                raise ValueError('Release file differs: ' + name)
            if digest(root / member) != expected:
                raise ValueError('Source snapshot differs: ' + name)
    print('PASS: complete ZIP and all', len(manifest['files']), 'source files match.')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('FAILED:', exc, file=sys.stderr)
        sys.exit(1)

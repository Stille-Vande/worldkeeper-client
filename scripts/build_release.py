#!/usr/bin/env python3
"""Build a deterministic, license-inclusive source payload; never publish it."""
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile

ROOT = Path(__file__).resolve().parents[1]
version = re.search(r"^VERSION\s*=\s*['\"]([^'\"]+)",
                    (ROOT / 'client/install.py').read_text(), re.M).group(1)
out = ROOT / 'dist'
out.mkdir(exist_ok=True)
archive = out / ('worldkeeper-client-' + version + '.tar.gz')
files = {str(p.relative_to(ROOT / 'client')): p for p in (ROOT / 'client').rglob('*')
         if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
for name in ('LICENSE','THIRD_PARTY_NOTICES.md'):files.setdefault(name,ROOT/name)
with archive.open('wb') as raw, gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0) as zipped:
    with tarfile.open(fileobj=zipped, mode='w') as tar:
        for name, path in sorted(files.items()):
            data = path.read_bytes()
            info = tarfile.TarInfo('worldkeeper-client/' + name)
            info.size = len(data)
            info.mode = 0o755 if name.endswith('.sh') else 0o644
            info.mtime = 0
            tar.addfile(info, io.BytesIO(data))
sha = hashlib.sha256(archive.read_bytes()).hexdigest()
notes=['Install from a Git checkout with install.py; use Client & updates for subsequent releases.','Approved updates verify published GitHub packages, show progress, and retain private management/database recovery snapshots.','Stop worlds and finish other jobs first. The updater attempts rollback after installation failures; uninstall.py retains export and backup options.']
info={'version':version,'filename':archive.name,'sha256':sha,'bytes':archive.stat().st_size,'platform':'linux-x86_64','console_port':5121,'notes':notes}
(out/'release.json').write_text(json.dumps(info,indent=2)+'\n')
(out / 'SHA256SUMS').write_text(sha + '  ' + archive.name + '\n'+hashlib.sha256((out/'release.json').read_bytes()).hexdigest()+'  release.json\n')
print(archive.name, sha)

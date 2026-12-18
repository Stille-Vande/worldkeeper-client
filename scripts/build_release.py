#!/usr/bin/env python3
"""Build a deterministic, license-inclusive source payload; never publish it."""
import gzip
import hashlib
import io
from pathlib import Path
import re
import tarfile

ROOT = Path(__file__).resolve().parents[1]
version = re.search(r"^VERSION\s*=\s*['\"]([^'\"]+)",
                    (ROOT / 'client/install.py').read_text(), re.M).group(1)
out = ROOT / 'dist'
out.mkdir(exist_ok=True)
archive = out / ('worldkeeper-client-' + version + '-source.tar.gz')
files = {str(p.relative_to(ROOT / 'client')): p for p in (ROOT / 'client').rglob('*')
         if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
files.update({name: ROOT / name for name in ('LICENSE', 'THIRD_PARTY_NOTICES.md')})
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
(out / 'SHA256SUMS').write_text(sha + '  ' + archive.name + '\n')
print(archive.name, sha)

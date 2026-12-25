#!/usr/bin/env python3
"""Mirror verified GitHub assets byte-for-byte; never construct a release here."""
import argparse,json,os,shutil,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'client'))
from worldkeeper import release_io,release_verify
from publish_release import validate

def replace_file(source,destination):
 if destination.is_symlink():raise ValueError('Refusing a symlink mirror target')
 fd,temporary=tempfile.mkstemp(prefix='.mirror-',dir=destination.parent)
 try:
  with os.fdopen(fd,'wb') as out,source.open('rb') as inp:
   shutil.copyfileobj(inp,out);out.flush();os.fsync(out.fileno());os.fchmod(out.fileno(),0o644)
  if release_verify.digest(Path(temporary))!=release_verify.digest(source):raise ValueError('Mirror copy differs from its verified source')
  os.replace(temporary,destination)
 finally:Path(temporary).unlink(missing_ok=True)

def mirror(destination,static,version=None):
 for path in (destination,static):
  if any(p.is_symlink() for p in (path,*path.parents)):raise ValueError('Mirror destinations must not contain symlinks')
  path.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(prefix='.download-',dir=destination) as temporary:
  stage=Path(temporary)
  if version:release_io.version(version)
  address=release_io.LATEST if version is None else release_io.REPOSITORY+'/releases/download/v'+version+'/release.json'
  raw=release_io.download(address,16384);info=release_io.metadata(json.loads(raw))
  if not info.get('commit') or version is not None and version!=info['version']:raise ValueError('Release has no matching source provenance')
  (stage/'release.json').write_bytes(raw);base=release_io.url(info).rsplit('/',1)[0]+'/'
  for name in (info['filename'],'SHA256SUMS','install.py','uninstall.py',info['filename']+'.sigstore.json'):
   release_io.download(base+name,release_io.MAX_ARCHIVE if name==info['filename'] else release_verify.MAX_BUNDLE,stage/name)
  if release_io.version(info['version'])<(0,9,3):release_io.download(base+'install.sh',release_verify.MAX_BUNDLE,stage/'install.sh')
  _,files=validate(stage,info['commit'])
  retained=destination/('v'+info['version'])
  if retained.exists():
   if retained.is_symlink() or {p.name for p in retained.iterdir()}!={p.name for p in files}:raise ValueError('Existing mirror is incomplete; inspect it manually')
   for path in files:
    if (retained/path.name).is_symlink() or release_verify.digest(retained/path.name)!=release_verify.digest(path):raise ValueError('Never replace different bytes for an existing release')
  else:
   for path in files:path.chmod(0o644)
   stage.chmod(0o755);stage.rename(retained)
  for name in (info['filename'],info['filename']+'.sigstore.json'):replace_file(retained/name,destination/name)
  for name in ('install.py','uninstall.py'):replace_file(retained/name,static/name)
  obsolete=static/'install.sh'
  if obsolete.is_symlink():raise ValueError('Refusing a symlink mirror target')
  obsolete.unlink(missing_ok=True)
  # Latest is changed last, after every immutable versioned asset is in place.
  replace_file(retained/'release.json',destination/'latest.json')
  return info

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--destination',type=Path,required=True);parser.add_argument('--static-destination',type=Path,required=True);parser.add_argument('--version')
 args=parser.parse_args();info=mirror(args.destination,args.static_destination,args.version)
 print('Mirrored GitHub release '+info['version']+'; source '+info['commit']+'; archive SHA-256 '+info['sha256'])
if __name__=='__main__':main()

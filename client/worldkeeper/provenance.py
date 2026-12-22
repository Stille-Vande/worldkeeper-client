"""Release authenticity records, separate from runtime filesystem integrity."""
import datetime,json,os,re,shutil,stat,tempfile
from pathlib import Path
from . import release_io,release_verify

FIELDS=('status','version','repository','commit','release','archive_sha256','method',
        'workflow','installed_at','installation_path')

def private_evidence(path):
 path=Path(path)
 if not path.is_absolute() or path.is_symlink():raise ValueError('Invalid release evidence directory')
 s=path.stat()
 if s.st_uid!=0 or s.st_mode&0o077 or not stat.S_ISDIR(s.st_mode):raise ValueError('Release evidence must be in a private root-owned directory')
 for name in ('release.json','release.tar.gz','attestation.json','verification.json'):
  f=path/name;s=f.lstat()
  if not stat.S_ISREG(s.st_mode) or s.st_uid!=0 or s.st_mode&0o022:raise ValueError('Release evidence is not root-controlled')
 return path

def prepare(root,version,evidence=None):
 value={'status':'UNVERIFIED','version':version,'repository':release_io.REPOSITORY,
        'commit':None,'release':None,'archive_sha256':None,'method':'Local source or legacy installer; no authenticated handoff',
        'workflow':None,'installation_path':str(root)}
 if evidence:
  evidence=private_evidence(evidence)
  if (evidence/'release.json').stat().st_size>16384 or (evidence/'verification.json').stat().st_size>16384:raise ValueError('Invalid release evidence size')
  info=release_io.metadata(json.loads((evidence/'release.json').read_text()));receipt=json.loads((evidence/'verification.json').read_text())
  if (info['version']!=version or receipt.get('version')!=version or receipt.get('status')!='VERIFIED'
      or receipt.get('commit')!=info.get('commit') or receipt.get('repository')!=release_io.REPOSITORY
      or receipt.get('workflow')!=release_verify.IDENTITY or receipt.get('archive_sha256')!=info['sha256']
      or (evidence/'release.tar.gz').stat().st_size!=info['bytes']
      or release_verify.digest(evidence/'release.tar.gz')!=info['sha256']):raise ValueError('Authenticated release evidence does not match this installation')
  # This receipt is produced only after cryptographic validation by the bootstrap
  # or updater. Its private root-owned handoff is part of that trusted boundary.
  value.update({k:receipt.get(k) for k in FIELDS if k in receipt})
 return value

def commit(root,value,evidence=None):
 folder=root/'provenance';folder.mkdir(mode=0o755,exist_ok=True)
 if folder.is_symlink():raise ValueError('Unsafe provenance directory')
 # The updater uses umask 077. Only the nonsecret summary directory is public;
 # retained evidence directories keep their private permissions.
 folder.chmod(0o755)
 if evidence:
  evidence=private_evidence(evidence)
  retained=folder/(value['version']+'-'+value['archive_sha256'])
  if not retained.exists():
   temporary=Path(tempfile.mkdtemp(prefix='.evidence-',dir=folder))
   try:
    for name in ('release.json','release.tar.gz','attestation.json','verification.json'):
     shutil.copyfile(evidence/name,temporary/name);(temporary/name).chmod(0o600)
    if release_verify.digest(temporary/'release.tar.gz')!=value['archive_sha256']:raise ValueError('Retained release archive failed verification')
    os.rename(temporary,retained)
   finally:
    if temporary.exists():shutil.rmtree(temporary)
  elif retained.is_symlink() or release_verify.digest(retained/'release.tar.gz')!=value['archive_sha256']:raise ValueError('Existing release evidence is damaged')
 value=dict(value,installed_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
 fd,name=tempfile.mkstemp(prefix='.installation-',dir=folder)
 try:
  with os.fdopen(fd,'w') as out:json.dump(value,out,indent=2);out.write('\n');out.flush();os.fsync(out.fileno());os.fchmod(out.fileno(),0o644)
  os.replace(name,folder/'installation.json')
 finally:Path(name).unlink(missing_ok=True)

def inspect(path='/provenance/installation.json'):
 path=Path(path)
 base={'status':'UNKNOWN','runtime_integrity':'UNKNOWN','note':'Release authenticity describes the installed archive. It is not a runtime filesystem or host security scan.'}
 try:
  if not path.exists():return base|{'message':'No installation provenance was recorded by the previous installer.'}
  if path.is_symlink() or path.stat().st_size>16384:raise ValueError('Invalid provenance record')
  value=json.loads(path.read_text())
  if not isinstance(value,dict) or value.get('status') not in ('VERIFIED','UNVERIFIED','FAILED','UNKNOWN'):raise ValueError('Invalid provenance status')
  return base|{k:value.get(k) for k in FIELDS}
 except (OSError,ValueError,TypeError):return base|{'message':'Installation provenance could not be read or validated.'}

if __name__=='__main__':
 import argparse
 parser=argparse.ArgumentParser(description='Inspect recorded release provenance; this does not scan runtime files.')
 parser.add_argument('--prefix',default='/opt/worldkeeper');args=parser.parse_args()
 print(json.dumps(inspect(Path(args.prefix)/'provenance/installation.json'),indent=2))

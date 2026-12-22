"""Official GitHub CLI verification; no application-defined cryptography.

The verifier pin is part of the reviewed installer, independent of release.json.
Public bundles require no GitHub account or token. The Sigstore trust roots are
obtained by the CLI's authenticated TUF client, never from our download website.
"""
import hashlib,json,os,stat,subprocess,tarfile
from pathlib import Path
from . import release_io

REPO='Stille-Vande/worldkeeper-client'
REPOSITORY_ID='1502103229'
OWNER_ID='165417504'
IDENTITY='https://github.com/'+REPO+'/.github/workflows/release.yml@refs/heads/main'
CLI_VERSION='2.108.0'
CLI_ARCHIVE='gh_'+CLI_VERSION+'_linux_amd64.tar.gz'
CLI_SHA256='09e70fd99387e52be0194131aafbac111d3404970ccc0a936f77654bba5f691e'
CLI_BYTES=15257291
CLI_BINARY_SHA256='2b97bfda7384af0f6015b4dbe90e5179e85d875e0f074d83b29a38c62ac11bba'
MAX_BUNDLE=4*1024**2

def digest(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as stream:
  for block in iter(lambda:stream.read(1024**2),b''):h.update(block)
 return h.hexdigest()

def verifier(work):
 """Extract only the digest-pinned official CLI executable into private staging."""
 archive=work/CLI_ARCHIVE
 if not archive.exists():
  release_io.download('https://github.com/cli/cli/releases/download/v'+CLI_VERSION+'/'+CLI_ARCHIVE,
                      CLI_BYTES,archive,CLI_SHA256,CLI_BYTES,repository='https://github.com/cli/cli')
 if archive.is_symlink() or archive.stat().st_size!=CLI_BYTES or digest(archive)!=CLI_SHA256:raise ValueError('Verifier archive failed integrity verification')
 target=work/'gh'
 if target.exists():
  if target.is_symlink() or digest(target)!=CLI_BINARY_SHA256:raise ValueError('Verifier executable changed')
  return target
 with tarfile.open(archive,'r:gz') as tar:
  name='gh_'+CLI_VERSION+'_linux_amd64/bin/gh'
  members=[m for m in tar if m.name==name]
  if len(members)!=1 or not members[0].isfile() or members[0].sparse or not 0<members[0].size<=128*1024**2:raise ValueError('Invalid verifier archive')
  h=hashlib.sha256();count=0
  with tar.extractfile(members[0]) as source,target.open('xb') as out:
   os.fchmod(out.fileno(),0o600)
   for block in iter(lambda:source.read(65536),b''):
    count+=len(block)
    if count>members[0].size:raise ValueError('Verifier exceeded size limit')
    h.update(block);out.write(block)
  if count!=members[0].size or h.hexdigest()!=CLI_BINARY_SHA256:raise ValueError('Verifier executable failed integrity verification')
 target.chmod(0o700);return target

def verify(archive,info,bundle,work):
 info=release_io.metadata(info)
 if not info.get('commit'):raise ValueError('This release predates authenticated builds; it cannot be marked verified or installed by this bootstrap')
 if archive.is_symlink() or archive.stat().st_size!=info['bytes'] or digest(archive)!=info['sha256']:raise ValueError('Release checksum mismatch')
 if bundle.is_symlink() or not 0<bundle.stat().st_size<=MAX_BUNDLE:raise ValueError('Invalid release attestation bundle')
 cli=verifier(work)
 home=work/'verification-home';home.mkdir(mode=0o700,exist_ok=True)
 # Do not read or forward personal CLI credentials, proxy settings or extensions.
 env={'PATH':'/usr/bin:/bin','HOME':str(home),'XDG_CONFIG_HOME':str(home/'config'),
      'XDG_CACHE_HOME':str(home/'cache'),'GH_CONFIG_DIR':str(home/'gh'),
      'GH_HOST':'github.com','GH_PROMPT_DISABLED':'1','GH_NO_UPDATE_NOTIFIER':'1',
      'GH_NO_EXTENSION_UPDATE_NOTIFIER':'1','LANG':'C.UTF-8'}
 args=[str(cli),'attestation','verify',str(archive),'--bundle',str(bundle),
       '--repo',REPO,'--cert-identity',IDENTITY,'--cert-oidc-issuer','https://token.actions.githubusercontent.com',
       '--source-ref','refs/heads/main','--source-digest',info['commit'],
       '--signer-digest',info['commit'],'--deny-self-hosted-runners','--format','json']
 output=work/'verification-result.json';log=work/'verification.log'
 with output.open('wb') as out,log.open('wb') as err:
  os.fchmod(out.fileno(),0o600);os.fchmod(err.fileno(),0o600)
  try:result=subprocess.run(args,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,timeout=180)
  except (OSError,subprocess.TimeoutExpired) as error:raise ValueError('Release authenticity verification could not complete; no installer was executed') from error
 if result.returncode!=0:raise ValueError('Release authenticity verification failed; no installer was executed')
 if output.stat().st_size>MAX_BUNDLE:raise ValueError('Verification response exceeded its limit')
 verified=json.loads(output.read_text())
 if not isinstance(verified,list) or not verified:raise ValueError('No verified release attestation')
 for item in verified:
  result=item['verificationResult'];cert=result['signature']['certificate']
  if (str(cert.get('sourceRepositoryIdentifier'))!=REPOSITORY_ID
      or str(cert.get('sourceRepositoryOwnerIdentifier'))!=OWNER_ID):raise ValueError('Untrusted release publisher identity')
  if result['statement'].get('predicateType')!='https://slsa.dev/provenance/v1':raise ValueError('Unexpected provenance statement')
 return {'status':'VERIFIED','method':'GitHub artifact attestation / Sigstore (GitHub CLI '+CLI_VERSION+')',
         'repository':release_io.REPOSITORY,'commit':info['commit'],'version':info['version'],
         'release':'v'+info['version'],'archive_sha256':info['sha256'],'workflow':IDENTITY}

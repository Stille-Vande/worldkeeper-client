"""Shared bootstrap for the Git checkout and generated website installers."""
import argparse,json,os,shutil,stat,subprocess,sys,tarfile,tempfile
from pathlib import Path
from worldkeeper import release_io,release_verify

# The launcher freezes the reviewed bootstrap code before any download. The
# elevated process executes that code from its argument, never a writable script.
FROZEN_SOURCE=None

def copy_regular(source,target,limit):
 fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  before=os.fstat(fd)
  if not stat.S_ISREG(before.st_mode) or before.st_size>limit:raise ValueError('Invalid handoff file')
  with os.fdopen(fd,'rb',closefd=False) as src,target.open('xb') as out:
   os.fchmod(out.fileno(),0o600);count=0
   for block in iter(lambda:src.read(65536),b''):
    count+=len(block)
    if count>limit:raise ValueError('Handoff file exceeds its limit')
    out.write(block)
   out.flush();os.fsync(out.fileno())
  after=os.fstat(fd)
  if count!=before.st_size or (before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns):raise ValueError('Handoff file changed during copying')
 finally:os.close(fd)

def trusted_python():
 path=Path(sys.executable).resolve()
 for node in (path,*path.parents):
  s=node.stat()
  if s.st_uid!=0 or s.st_mode&0o022:raise ValueError('Privilege handoff requires a root-controlled system Python')
 return str(path)

def acquire(work,selected=None):
 address=release_io.LATEST if selected is None else release_io.REPOSITORY+'/releases/download/v'+selected+'/release.json'
 raw=release_io.download(address,16384);info=release_io.metadata(json.loads(raw))
 if selected is not None and info['version']!=selected:raise ValueError('The release does not match the requested version')
 if not info.get('commit'):raise ValueError('This release has no authenticated build provenance; use a newer release')
 (work/'release.json').write_bytes(raw)
 release_io.download(release_io.url(info),release_io.MAX_ARCHIVE,work/info['filename'],info['sha256'],info['bytes'])
 release_io.download(release_io.url(info)+'.sigstore.json',release_verify.MAX_BUNDLE,work/'attestation.json')
 return info

def receive(work,source,selected):
 source=Path(source)
 if not source.is_absolute():raise ValueError('Handoff directory must be absolute')
 copy_regular(source/'release.json',work/'release.json',16384)
 info=release_io.metadata(json.loads((work/'release.json').read_text()))
 if info['version']!=selected:raise ValueError('Handoff version changed')
 copy_regular(source/info['filename'],work/info['filename'],release_io.MAX_ARCHIVE)
 copy_regular(source/'attestation.json',work/'attestation.json',release_verify.MAX_BUNDLE)
 copy_regular(source/release_verify.CLI_ARCHIVE,work/release_verify.CLI_ARCHIVE,release_verify.CLI_BYTES)
 return info

def main(argv=None):
 parser=argparse.ArgumentParser(description='Download and authenticate the official Worldkeeper release, then install it.')
 parser.add_argument('--version',help='Install exactly this published version (for example 0.9.0)')
 parser.add_argument('--verify-only',action='store_true',help='Verify the release without requesting root or changing an installation')
 parser.add_argument('--prefix',default='/opt/worldkeeper')
 parser.add_argument('--listen');parser.add_argument('--hostname');parser.add_argument('--port',type=int)
 parser.add_argument('--handoff',help=argparse.SUPPRESS)
 args=parser.parse_args(argv)
 if args.version:release_io.version(args.version)
 if sys.version_info<(3,9) or sys.platform!='linux' or os.uname().machine not in ('x86_64','amd64'):raise ValueError('Worldkeeper requires Linux x86-64 and Python 3.9 or newer')
 if args.handoff and (os.geteuid()!=0 or args.verify_only or not args.version):raise ValueError('Invalid privileged handoff')
 # A root invocation must never stage code in a user-selected TMPDIR.
 previous=os.umask(0o077)
 try:
  with tempfile.TemporaryDirectory(prefix='worldkeeper-install-',dir='/var/tmp' if os.geteuid()==0 else None) as temporary:
   work=Path(temporary);work.chmod(0o700)
   info=receive(work,args.handoff,args.version) if args.handoff else acquire(work,args.version)
   archive=work/info['filename'];receipt=release_verify.verify(archive,info,work/'attestation.json',work)
   source=release_io.extract(archive,work/'source');release_io.validate_payload(source,info)
   print('VERIFIED: Worldkeeper '+info['version']+' from '+info['commit'],flush=True)
   if args.verify_only:
    print('Verification only. No installation was changed.');return 0
   install_args=['--prefix',args.prefix]
   for option in ('listen','hostname','port'):
    if getattr(args,option) is not None:install_args+=['--'+option,str(getattr(args,option))]
   if os.geteuid()!=0:
    if not FROZEN_SOURCE:raise ValueError('Use the repository or published bootstrap entry point')
    print('The release is verified. Administrative privileges are now needed to install it.',flush=True)
    # The root process copies into new root-controlled staging and repeats hash
    # and identity verification. It never executes this user's extracted files.
    return subprocess.call(['/usr/bin/sudo','--',trusted_python(),'-I','-c',FROZEN_SOURCE,
                            '--handoff',str(work),'--version',info['version'],*install_args])
   evidence=work/'evidence';evidence.mkdir(mode=0o700)
   for original,name,limit in ((archive,'release.tar.gz',release_io.MAX_ARCHIVE),
                               (work/'release.json','release.json',16384),
                               (work/'attestation.json','attestation.json',release_verify.MAX_BUNDLE)):
    copy_regular(original,evidence/name,limit)
   (evidence/'verification.json').write_text(json.dumps(receipt,indent=2)+'\n')
   env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','DOCKER_','COMPOSE_','GH_','GITHUB_'))}
   env.update(PATH='/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin',PYTHONNOUSERSITE='1')
   return subprocess.call([trusted_python(),str(source/'install.py'),*install_args,'--release-evidence',str(evidence)],env=env)
 finally:os.umask(previous)

def entry():
 try:return main()
 except (ValueError,OSError,KeyError,TypeError,EOFError,tarfile.TarError) as error:
  print('Worldkeeper installation stopped: '+str(error),file=sys.stderr);return 1

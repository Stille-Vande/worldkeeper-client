"""Bounded downloads and extraction for the fixed Worldkeeper GitHub repository."""
import gzip,hashlib,json,os,re,tarfile,urllib.request,urllib.error
from pathlib import Path
from urllib.parse import urlsplit,urljoin

REPOSITORY='https://github.com/Stille-Vande/worldkeeper-client'
LATEST=REPOSITORY+'/releases/latest/download/release.json'
MAX_ARCHIVE=64*1024**2
MAX_EXPANDED=128*1024**2
REQUIRED=('install.py','uninstall.py','installer_database.py','maintenance_lock.py',
          'Dockerfile','requirements.txt','database/Dockerfile','edge/Dockerfile',
          'runtime/Dockerfile','runtime/start.sh','nwsync/Dockerfile','updater/Dockerfile',
          'updater/runner.py','worldkeeper/agent.py','worldkeeper/web.py',
          'worldkeeper/static/index.html','worldkeeper/static/client.js','worldkeeper/static/updates.js')

class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None

def open_url(address):
 # No ambient proxy credentials, cookies or automatic redirects.
 opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
 try:return opener.open(urllib.request.Request(address,headers={'User-Agent':'Worldkeeper-release-client/2','Accept-Encoding':'identity'}),timeout=30)
 except urllib.error.HTTPError as response:
  if response.code in (301,302,303,307,308):return response
  response.close();raise ValueError('Release download unavailable') from None

def version(value):
 if not isinstance(value,str) or not re.fullmatch(r'[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}',value):raise ValueError('Invalid release version')
 return tuple(map(int,value.split('.')))

def metadata(value):
 if not isinstance(value,dict):raise ValueError('Invalid release metadata')
 version(value.get('version'))
 if (value.get('filename')!='worldkeeper-client-'+value['version']+'.tar.gz'
     or not isinstance(value.get('sha256'),str) or not re.fullmatch('[a-f0-9]{64}',value['sha256'])
     or type(value.get('bytes')) is not int or not 0<value['bytes']<=MAX_ARCHIVE
     or value.get('platform')!='linux-x86_64'):raise ValueError('Invalid release artifact')
 notes=value.get('notes',[])
 if not isinstance(notes,list) or len(notes)>20 or any(not isinstance(n,str) or len(n)>500 for n in notes):raise ValueError('Invalid release notes')
 result={k:value[k] for k in ('version','filename','sha256','bytes','platform')}|{'notes':notes}
 if 'commit' in value or 'repository' in value:
  if value.get('repository')!=REPOSITORY or not isinstance(value.get('commit'),str) or not re.fullmatch('[a-f0-9]{40}',value['commit']):raise ValueError('Invalid release source identity')
  result.update(repository=REPOSITORY,commit=value['commit'])
 return result

def url(info):
 info=metadata(info)
 return REPOSITORY+'/releases/download/v'+info['version']+'/'+info['filename']

def allowed_url(value,repository=REPOSITORY):
 p=urlsplit(value)
 if p.scheme!='https' or p.username or p.password or p.port not in (None,443) or p.fragment:raise ValueError('Unsafe release URL')
 if p.hostname=='github.com':
  if not p.path.startswith(urlsplit(repository).path+'/releases/'):raise ValueError('Unexpected repository')
 elif p.hostname not in ('release-assets.githubusercontent.com','objects.githubusercontent.com'):raise ValueError('Unexpected download host')
 return value

def download(address,limit,destination=None,expected_sha=None,expected_bytes=None,repository=REPOSITORY):
 digest=hashlib.sha256();count=0;raw=bytearray()
 # Redirects are necessary for GitHub assets; validate each hop explicitly.
 try:
  for hop in range(4):
   allowed_url(address,repository)
   with open_url(address) as response:
    if response.status in (301,302,303,307,308):
     address=urljoin(address,response.headers.get('Location',''));allowed_url(address,repository);continue
    if response.status!=200:raise ValueError('Release download unavailable')
    stream=destination.open('xb') if destination else None
    try:
     if stream:os.fchmod(stream.fileno(),0o600)
     while block:=response.read(4096):
      count+=len(block)
      if count>limit:raise ValueError('Release download exceeded its limit')
      digest.update(block)
      if stream:stream.write(block)
      else:raw.extend(block)
    finally:
     if stream:stream.flush();os.fsync(stream.fileno());stream.close()
    if expected_bytes is not None and count!=expected_bytes:raise ValueError('Release size mismatch')
    if expected_sha is not None and digest.hexdigest()!=expected_sha:raise ValueError('Release checksum mismatch')
    return bytes(raw)
  raise ValueError('Too many release redirects')
 except (OSError,urllib.error.URLError) as error:raise ValueError('Release download interrupted or unavailable') from error

class ExpandedReader:
 """Count the entire gzip stream, including TAR extension headers and padding."""
 def __init__(self,stream,limit):self.stream=stream;self.limit=limit;self.count=0
 def read(self,size=-1):
  block=self.stream.read(min(size if size>=0 else self.limit+1,self.limit-self.count+1));self.count+=len(block)
  if self.count>self.limit:raise ValueError('Release decompression exceeded its limit')
  return block

def extract(archive,target):
 target=Path(target)
 if any(p.is_symlink() for p in (target,*target.parents)):raise ValueError('Unsafe extraction directory')
 seen={}
 with gzip.open(archive,'rb') as zipped:
  expanded=ExpandedReader(zipped,MAX_EXPANDED+4*1024**2)
  with tarfile.open(fileobj=expanded,mode='r|') as tar:
   _extract_members(tar,target,seen)
  while expanded.read(65536):pass
 root=target/'worldkeeper-client'
 if not (root/'install.py').is_file():raise ValueError('Release installer missing')
 # Private staging remains private; source directories copied into images must
 # be readable by the unprivileged application user.
 for directory in (root,*(p for p in root.rglob('*') if p.is_dir())):directory.chmod(0o755)
 return root

def _extract_members(tar,target,seen):
 total=0;written=0
 for member in tar:
  name=member.name.rstrip('/') if member.isdir() else member.name;parts=name.split('/')
  if (not name or '\\' in name or any(p in ('','.','..') for p in parts)
      or any(ord(c)<32 for c in name) or parts[0]!='worldkeeper-client'
      or name in seen or not (member.isdir() or member.isfile()) or member.sparse
      or member.size<0 or member.isdir() and member.size!=0
      or any(seen.get('/'.join(parts[:n]))=='file' for n in range(1,len(parts)))
      or member.isfile() and any(k.startswith(name+'/') for k in seen)):raise ValueError('Unsafe release archive')
  seen[name]='directory' if member.isdir() else 'file';total+=member.size
  if len(seen)>2000 or total>MAX_EXPANDED:raise ValueError('Release archive exceeded its limits')
  p=target.joinpath(*parts)
  if any(v.is_symlink() for v in (p,*p.parents)):raise ValueError('Unsafe extraction path')
  if member.isdir():p.mkdir(parents=True,exist_ok=True)
  else:
   p.parent.mkdir(parents=True,exist_ok=True)
   count=0
   with tar.extractfile(member) as source,p.open('xb') as out:
    while block:=source.read(65536):
     count+=len(block);written+=len(block)
     if count>member.size or written>MAX_EXPANDED:raise ValueError('Release extraction exceeded its limits')
     out.write(block)
    if count!=member.size:raise ValueError('Truncated release member')
   p.chmod(0o755 if p.suffix=='.sh' else 0o644)

def validate_payload(root,info):
 for name in REQUIRED:
  path=root/name
  if not path.is_file() or path.is_symlink():raise ValueError('Release is missing a required application file: '+name)
 # Read source text, never execute it to discover a version.
 for name in ('install.py','worldkeeper/agent.py'):
  match=re.search(r"^VERSION\s*=\s*['\"]([^'\"]+)",(root/name).read_text(),re.M)
  if not match or match[1]!=info['version']:raise ValueError('Release version does not match its source')
 source=json.loads((root/'release-source.json').read_text())
 if source!={'repository':REPOSITORY,'commit':info.get('commit'),'version':info['version']}:raise ValueError('Release source record does not match verified provenance')

"""Bounded downloads and extraction for the fixed Worldkeeper GitHub repository."""
import hashlib,json,re,tarfile
from pathlib import Path
from urllib.parse import urlsplit,urljoin
import requests

REPOSITORY='https://github.com/Stille-Vande/worldkeeper-client'
LATEST=REPOSITORY+'/releases/latest/download/release.json'
MAX_ARCHIVE=64*1024**2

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
 return {k:value[k] for k in ('version','filename','sha256','bytes','platform')}|{'notes':notes}

def url(info):
 info=metadata(info)
 return REPOSITORY+'/releases/download/v'+info['version']+'/'+info['filename']

def allowed_url(value):
 p=urlsplit(value)
 if p.scheme!='https' or p.username or p.password or p.port not in (None,443) or p.fragment:raise ValueError('Unsafe release URL')
 if p.hostname=='github.com':
  if not p.path.startswith('/Stille-Vande/worldkeeper-client/releases/'):raise ValueError('Unexpected repository')
 elif p.hostname not in ('release-assets.githubusercontent.com','objects.githubusercontent.com'):raise ValueError('Unexpected download host')
 return value

def download(address,limit,destination=None,expected_sha=None,expected_bytes=None):
 digest=hashlib.sha256();count=0;raw=bytearray()
 # Redirects are necessary for GitHub assets; validate each hop explicitly.
 with requests.Session() as http:
  http.trust_env=False
  for hop in range(4):
   allowed_url(address)
   with http.get(address,headers={'User-Agent':'Worldkeeper-release-client/1'},timeout=(10,30),allow_redirects=False,stream=True) as response:
    if response.status_code in (301,302,303,307,308):
     address=urljoin(address,response.headers.get('Location',''));allowed_url(address);continue
    if response.status_code!=200:raise ValueError('Release download unavailable')
    stream=destination.open('xb') if destination else None
    try:
     for block in response.iter_content(4096):
      count+=len(block)
      if count>limit:raise ValueError('Release download exceeded its limit')
      digest.update(block)
      if stream:stream.write(block)
      else:raw.extend(block)
    finally:
     if stream:stream.close()
    if expected_bytes is not None and count!=expected_bytes:raise ValueError('Release size mismatch')
    if expected_sha is not None and digest.hexdigest()!=expected_sha:raise ValueError('Release checksum mismatch')
    return bytes(raw)
  raise ValueError('Too many release redirects')

def extract(archive,target):
 seen=set();total=0
 with tarfile.open(archive,'r:gz') as tar:
  for member in tar:
   name=member.name.rstrip('/') if member.isdir() else member.name;parts=name.split('/')
   if (not name or '\\' in name or any(p in ('','.','..') for p in parts)
       or any(ord(c)<32 for c in name) or parts[0]!='worldkeeper-client'
       or name in seen or not (member.isdir() or member.isfile()) or member.sparse):raise ValueError('Unsafe release archive')
   seen.add(name);total+=member.size
   if len(seen)>2000 or total>128*1024**2:raise ValueError('Release archive exceeded its limits')
   p=target.joinpath(*parts)
   if member.isdir():p.mkdir(parents=True,exist_ok=True)
   else:
    p.parent.mkdir(parents=True,exist_ok=True)
    with tar.extractfile(member) as source,p.open('xb') as out:
     while block:=source.read(65536):out.write(block)
    p.chmod(0o755 if p.suffix=='.sh' else 0o644)
 root=target/'worldkeeper-client'
 if not (root/'install.py').is_file():raise ValueError('Release installer missing')
 # Docker preserves nested directory modes. The helper has a private umask;
 # public source paths inside the build context must still be readable by UID 1000.
 for directory in (root,*(p for p in root.rglob('*') if p.is_dir())):directory.chmod(0o755)
 return root

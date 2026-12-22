#!/usr/bin/env python3
"""Remove one local Worldkeeper installation, optionally exporting its worlds first."""
import argparse,hashlib,http.client,json,os,pwd,re,secrets,shutil,socket,stat,subprocess,sys,time,zipfile
from pathlib import Path

LABEL='worldkeeper.installation'
IMAGE=re.compile(r'worldkeeper-(?:client|engine|database|nwsync|edge|updater):[0-9]+\.[0-9]+\.[0-9]+')

def require(value,message):
 if not value:raise RuntimeError(message)
def docker(*args):
 env={k:v for k,v in os.environ.items() if not k.startswith('DOCKER_')};env['PATH']='/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin'
 p=subprocess.run(['docker','--host','unix:///var/run/docker.sock',*args],capture_output=True,text=True,env=env)
 require(p.returncode==0,'Docker '+args[0]+' failed. No further removal was performed. Check the local Docker service and retry.')
 return p.stdout
def inspect_all(kind,ids):return [json.loads(docker(kind,'inspect',v))[0] for v in ids]
def beneath(path,parent):
 try:Path(path).relative_to(parent);return True
 except ValueError:return False
def safe_path(path):
 path=Path(path)
 require(path.is_absolute() and '..' not in path.parts and all(ord(c)>=32 for c in str(path)) and not any(p.is_symlink() for p in (path,*path.parents)),'Use an absolute path without links or parent traversal.')
 return path
def installation(prefix):
 root=safe_path(prefix)
 require(len(root.parts)>=3 and root not in {Path(p.pw_dir) for p in pwd.getpwall()},'Choose the dedicated Worldkeeper installation directory.')
 cfgpath=root/'data/installation.json';compose=root/'compose.json'
 for path in (cfgpath,compose):
  safe_path(path);require(path.is_file() and path.stat().st_size<1024**2,'This is not a complete Worldkeeper installation.')
 cfg=json.loads(cfgpath.read_text());require(re.fullmatch('[a-f0-9]{12}',cfg.get('id','')) and cfg.get('host_data')==str(root/'data'),'Installation identity/path mismatch.')
 c=json.loads(compose.read_text());require(c.get('name')=='worldkeeper-'+cfg['id'],'Compose ownership mismatch.')
 require(all(v.get('labels',{}).get(LABEL)==cfg['id'] for v in c.get('services',{}).values()),'Compose service ownership mismatch.')
 return root,cfg
def no_mounts(root):
 for line in Path('/proc/self/mountinfo').read_text().splitlines():
  mounted=Path(re.sub(r'\\([0-7]{3})',lambda m:chr(int(m[1],8)),line.split()[4]))
  require(not beneath(mounted,root),'Installation contains a mounted filesystem. Unmount it before removal; nothing has been deleted.')
def inventory(root,cfg):
 all_containers=inspect_all('container',docker('container','ls','-aq').split());owned=[]
 for c in all_containers:
  owner=(c.get('Config',{}).get('Labels') or {}).get(LABEL)
  if owner==cfg['id']:
   for mount in c.get('Mounts',[]):
    require(mount['Type']=='tmpfs' or (mount['Type']=='bind' and (beneath(mount['Source'],root) or mount['Source']=='/var/run/docker.sock')),'An owned container uses data outside this installation. Preserve it manually before removing the client.')
   owned.append(c)
  else:
   require(not any(m.get('Type')=='bind' and beneath(m.get('Source',''),root) for m in c.get('Mounts',[])),'Another container uses this installation directory. Resolve that dependency before removal.')
 ids={c['Id'] for c in owned};networks=[]
 for n in inspect_all('network',docker('network','ls','-q').split()):
  labels=n.get('Labels') or {}
  if labels.get(LABEL)==cfg['id'] or labels.get('com.docker.compose.project')=='worldkeeper-'+cfg['id']:
   require(set((n.get('Containers') or {}))<=ids,'Another container uses an installation network. Resolve that dependency before removal.');networks.append(n)
 versions={p.name for p in (root/'releases').iterdir() if p.is_dir() and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',p.name)} if (root/'releases').is_dir() else set()
 versions.add(cfg.get('version',''));tags=[]
 others={c['Image'] for c in all_containers if c['Id'] not in ids}
 for line in docker('image','ls','--format','{{.Repository}}:{{.Tag}} {{.ID}}','--no-trunc').splitlines():
  tag,image=line.split()
  if IMAGE.fullmatch(tag) and tag.split(':')[1] in versions and image not in others:tags.append(tag)
 no_mounts(root);return owned,networks,sorted(set(tags))
def sha256(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1024**2),b''):h.update(block)
 return h.hexdigest()
def verify_zip(path):
 with zipfile.ZipFile(path) as z:require(z.testzip() is None,'ZIP integrity verification failed. Removal cancelled.')
def maintenance(root,data):
 class Local(http.client.HTTPConnection):
  def connect(self):
   self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);self.sock.settimeout(60);self.sock.connect(str(root/'run/agent.sock'))
 c=Local('localhost',timeout=60)
 try:
  c.request('POST','/maintenance',json.dumps(data),{'Content-Type':'application/json'});r=c.getresponse();value=json.loads(r.read(1024**2))
  require(r.status==200,value.get('error','Client export unavailable. Update to client 0.7.0 or newer and ensure its management services are running.'))
  return value
 finally:c.close()
def exports(root,cfg,target):
 cfg['_maintenance_lease']=secrets.token_hex(16);job=maintenance(root,{'action':'export_all','lease':cfg['_maintenance_lease']});last=None
 while True:
  value=maintenance(root,{'action':'status','id':job['id']})
  if value.get('message')!=last:print(value.get('message','Exporting…'),flush=True);last=value.get('message')
  require(value.get('state')!='failed',value.get('message','World export failed. Nothing was removed.'))
  if value.get('state')=='complete':break
  time.sleep(2)
 require(value.get('state')=='complete' and value.get('kind')=='export' and re.fullmatch('[a-f0-9]{32}',value.get('id','')),'World export did not complete. Nothing will be removed.')
 copied=[]
 for row in value['exports']:
  name=row['filename'];require(re.fullmatch(r'[a-z][a-z0-9-]{1,45}\.zip',name),'Invalid export receipt.')
  source=safe_path(root/'data/transfers'/value['id']/name);dest=target/name
  require(source.stat().st_size==row['bytes'] and sha256(source)==row['sha256'],'Export checksum mismatch. Removal cancelled.')
  with source.open('rb') as src,dest.open('xb') as out:os.chmod(dest,0o600);shutil.copyfileobj(src,out,1024**2);out.flush();os.fsync(out.fileno())
  require(sha256(dest)==row['sha256'],'Copied export checksum mismatch. Removal cancelled.');verify_zip(dest);copied.append(row)
 (target/'worlds.json').write_text(json.dumps(copied,indent=2)+'\n');(target/'worlds.json').chmod(0o600)
 return value['id']
def recovery(root,target,export_id):
 """Cold safety copy also keeps unprovisioned imports, cache and local accounts."""
 dest=target/'installation-recovery.zip';records=[];directories=[];skipped=[]
 with dest.open('xb') as out:
  os.chmod(dest,0o600)
  with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=3,allowZip64=True) as z:
   for base,dirs,names in os.walk(root,followlinks=False):
    # Per-world ZIPs were copied separately; avoid storing them twice.
    if Path(base)==root/'data/transfers':dirs[:]=[n for n in dirs if n!=export_id]
    for name in sorted(dirs+names):
     path=Path(base)/name;s=path.lstat();rel=path.relative_to(root).as_posix()
     require(not stat.S_ISLNK(s.st_mode),'Recovery contains a symbolic link. Nothing will be removed.')
     if stat.S_ISSOCK(s.st_mode):skipped.append(rel);continue
     require(stat.S_ISREG(s.st_mode) or stat.S_ISDIR(s.st_mode),'Recovery contains an unsupported special file. Nothing will be removed.')
     if stat.S_ISDIR(s.st_mode):
      z.writestr(rel+'/',b'');directories.append({'path':rel,'uid':s.st_uid,'gid':s.st_gid,'mode':stat.S_IMODE(s.st_mode)})
     else:
      z.write(path,rel);records.append({'path':rel,'sha256':sha256(path),'bytes':s.st_size,'uid':s.st_uid,'gid':s.st_gid,'mode':stat.S_IMODE(s.st_mode)})
   z.writestr('WORLDKEEPER-RECOVERY.json',json.dumps({'root':str(root),'files':records,'directories':directories,'verification':'SHA256_CONTENT','restoration_tested':False,'omitted_runtime_sockets':skipped,'note':'Cold installation safety copy. Contains local accounts and secrets. Per-world ZIPs use the client Import feature; full installation recovery requires an administrator to restore ownership, paths and matching images.'}))
  out.flush();os.fsync(out.fileno())
 verify_zip(dest)
 # Verify the archived bytes against the source checksum inventory as well as ZIP CRC.
 with zipfile.ZipFile(dest) as z:
  for row in records:
   h=hashlib.sha256()
   with z.open(row['path']) as f:
    for block in iter(lambda:f.read(1024**2),b''):h.update(block)
   require(h.hexdigest()==row['sha256'],'Recovery checksum verification failed. Nothing will be removed.')
 (target/'SHA256SUMS').write_text(''.join(sha256(p)+'  '+p.name+'\n' for p in sorted(target.glob('*.zip'))))

def main(argv=None):
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--prefix',default='/opt/worldkeeper');parser.add_argument('--backup-dir',help='Parent directory for a new private backup folder');parser.add_argument('--preview',action='store_true',help='Only list the installation resources; change nothing');args=parser.parse_args(argv)
 require(os.geteuid()==0 and sys.platform=='linux','Run with sudo on the Linux host where Worldkeeper is installed.')
 os.umask(0o077);root,cfg=installation(args.prefix)
 import fcntl
 lock_fd=os.open(root/'.maintenance.lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
 try:fcntl.flock(lock_fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:os.close(lock_fd);raise RuntimeError('Wait for the active client update or installer to finish.') from None
 try:return remove_installation(root,cfg,args)
 finally:
  if root.exists() and cfg.get('_maintenance_lease'):
   try:maintenance(root,{'action':'cancel','lease':cfg['_maintenance_lease']})
   except Exception:pass
  os.close(lock_fd)

def remove_installation(root,cfg,args):
 containers,networks,images=inventory(root,cfg)
 print('Installation: '+str(root));print('Containers: '+', '.join(c['Name'].lstrip('/') for c in containers));print('Networks: '+', '.join(n['Name'] for n in networks));print('Unused client image tags: '+', '.join(images))
 print('Removal deletes all local worlds, saves, databases, accounts, imports, downloads, credentials and installed releases in this directory. Docker and unrelated applications remain installed.')
 if args.preview:return
 require(sys.stdin.isatty(),'Run interactively to choose backups and confirm removal.')
 answer=input('Save worlds and a complete installation recovery backup first? [Y/n] ').strip().lower();require(answer in ('','y','yes','n','no'),'Cancelled.')
 backup=answer not in ('n','no');target=None;export_id='';running=[c['Id'] for c in containers if c['State']['Running']]
 require(not any(c['State']['Running'] and ((c['Config'].get('Labels') or {}).get('worldkeeper.world') or (c['Config'].get('Labels') or {}).get('worldkeeper.nwsync')) for c in containers),'Stop running worlds and wait for builds in the client before uninstalling. Then rerun this command.')
 require(input('Type the installation path to permanently remove it: ').strip()==str(root),'Cancelled.')
 if backup:
  user=pwd.getpwnam(os.environ.get('SUDO_USER','root'));base=safe_path(args.backup_dir or str(Path(user.pw_dir)/'Worldkeeper-backups'));require(not beneath(base,root),'Backups must be outside the installation directory.')
  base.mkdir(parents=True,exist_ok=True);target=base/(cfg['id']+'-'+time.strftime('%Y%m%d-%H%M%S'));target.mkdir(mode=0o700)
  print('Exporting all worlds with the client exporter. This requires client 0.7.0 or newer and its management services to be running.',flush=True)
  export_id=exports(root,cfg,target);print('World ZIPs verified. Preparing the cold installation recovery backup.',flush=True)
 # Stop the worker first so it cannot recreate containers during removal.
 containers,networks,images=inventory(root,cfg);containers.sort(key=lambda c:0 if c['Name'].endswith('-agent') else 1)
 try:
  for c in containers:
   if c['State']['Running']:docker('container','stop','--time','60',c['Id'])
  if backup:
   recovery(root,target,export_id)
   for p in [target,*target.iterdir()]:os.chown(p,user.pw_uid,user.pw_gid)
   os.chown(base,user.pw_uid,user.pw_gid);print('Verified backups: '+str(target),flush=True)
 except Exception:
  for cid in running:
   try:docker('container','start',cid)
   except Exception:pass
  raise
 containers,networks,images=inventory(root,cfg)
 require(not any(c['State']['Running'] for c in containers),'A service restarted during removal; retry after stopping it.')
 for c in containers:docker('container','rm',c['Id'])
 for n in networks:docker('network','rm',n['Id'])
 remaining=[]
 for tag in images:
  try:docker('image','rm',tag)
  except RuntimeError:remaining.append(tag)
 require(not inventory(root,cfg)[0],'Installation containers remain; data was retained.')
 no_mounts(root);shutil.rmtree(root)
 print('Worldkeeper removed. Docker, shared base images/build cache, external databases, and firewall/router rules are unchanged.')
 if remaining:print('Image tags retained because Docker still uses them: '+', '.join(remaining))
 if backup:print('Import the per-world ZIPs in Worldkeeper → Export & import on a new installation. Backups: '+str(target))

if __name__=='__main__':
 try:main()
 except (Exception,KeyboardInterrupt) as error:raise SystemExit('Removal stopped: '+str(error)) from None

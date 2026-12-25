"""Pinned, isolated player-resource builds and a read-only public HTTP tree."""
import hashlib,ipaddress,os,re,secrets,shutil,threading,time
from pathlib import Path
from urllib.parse import urlsplit
from .common import Fault,require,safe,ident,read_json,atomic_json,checksum
from .module_formats import module_dependencies

FILE=re.compile(r'(?:manifests/[a-f0-9]{40}|data/sha1/([a-f0-9]{2})/([a-f0-9]{2})/([a-f0-9]{40}))')

def public(agent,w):return safe(agent.root,'public-nwsync/'+ident(w['id']))
def origin(agent,value):
 require(isinstance(value,str) and len(value)<=300,'Enter the address players use to reach this host.')
 try:p=urlsplit(value);port=p.port or (443 if p.scheme=='https' else 80)
 except ValueError:raise Fault('Invalid download address.') from None
 require(p.scheme in ('http','https') and p.hostname and not p.username and not p.password and p.path in ('','/') and not p.query and not p.fragment and re.fullmatch(r'[A-Za-z0-9.-]+',p.hostname),'Use an HTTP(S) address without a path or credentials.')
 require(port==agent.config.get('console_port',5121),'NWSync must use the same TCP port as administration.')
 try:
  ip=ipaddress.ip_address(p.hostname);require(not ip.is_loopback and not ip.is_unspecified and not ip.is_multicast,'Use a LAN or public address reachable by players, not localhost.')
 except ValueError:require(p.hostname.lower() not in ('localhost','localhost.localdomain'),'Use an address reachable by players.')
 from .security import policy
 return ('https' if policy(agent)['nwsync_https'] else 'http')+'://'+p.hostname.lower()+':'+str(port)

def sources(agent,w):
 home=safe(agent.root,'instances/'+w['id']+'/home');module=safe(home,'modules/'+w['config']['module']);require(module.is_file(),'The selected module is missing.',409)
 deps=module_dependencies(module);files={'modules/'+module.name:module}
 for folder,names,suffix in [('hak',deps['haks'],'.hak'),('tlk',[deps['tlk']] if deps['tlk'] else [],'.tlk')]:
  directory=safe(home,folder)
  for name in names:
   require(isinstance(name,str) and re.fullmatch(r'[A-Za-z0-9_ .-]{1,64}',name) and name not in ('.','..'),'Unsafe module dependency name.',409)
   filename=name.lower()+suffix
   matches=[p for p in directory.iterdir() if p.name.lower()==filename] if directory.is_dir() else []
   require(len(matches)==1,'Missing or ambiguous player dependency: '+folder+'/'+filename,409)
   path=safe(home,folder+'/'+matches[0].name);require(path.is_file(),'Missing player dependency: '+filename,409);files[folder+'/'+filename]=path
 return files

def fingerprint(files):
 hashes={}
 for name,path in files.items():
  digest=hashlib.sha256()
  with path.open('rb') as stream:
   for block in iter(lambda:stream.read(1024**2),b''):digest.update(block)
  hashes[name]=digest.hexdigest()
 return checksum(hashes)

def signature(files):return {name:[p.stat().st_size,p.stat().st_mtime_ns,p.stat().st_ino] for name,p in files.items()}
def publish_access(agent,w):
 root=public(agent,w);root.mkdir(parents=True,exist_ok=True)
 # Derived public delivery marker, not an authoritative management record.
 marker=safe(root,'enabled.json');ns=w.get('nwsync',{})
 if ns.get('enabled') and ns.get('hash') and w['phase']!='archived':atomic_json(marker,{'enabled':True})
 else:marker.unlink(missing_ok=True)

def status(agent,w):
 ns=w.get('nwsync',{});error='';needed=False;changed=False
 try:
  files=sources(agent,w);needed=len(files)>1;changed=needed and signature(files)!=ns.get('signature')
 except (Fault,OSError,ValueError) as e:error=str(e)
 base=ns.get('origin') or agent.config.get('nwsync_origin','')
 if base:
  try:base=origin(agent,base)
  except Fault:pass
 running=agent.engine(w);live={}
 if running and running['State'].get('Running'):
  env=dict(x.split('=',1) for x in running.get('Config',{}).get('Env',[]) if '=' in x)
  live={'url':env.get('NWN_NWSYNCURL',''),'hash':env.get('NWN_NWSYNCHASH','')}
 state=ns.get('state','not-built')
 if state=='building' and not agent.busy:state='interrupted'
 return {'state':state,'enabled':ns.get('enabled',False),'needed':needed,'origin':base,'url':base+'/nwsync/'+w['id']+'/' if base else '', 'hash':ns.get('hash',''),'built_at':ns.get('built_at'),'bytes':ns.get('bytes',0),'changed':changed,'error':error or ns.get('error',''),'live':live,'revision':checksum(ns),'busy':agent.busy,'port':agent.config.get('console_port',5121),'listen':agent.config.get('console_listen','127.0.0.1'),'note':'NWSync starts disabled and does no preparation during module downloads. Enable it here to prepare automatic HAK/TLK downloads for players. Additional installation files remain available through Player files. Downloads use the administration TCP port and do not require a browser login.'}

def configure(agent,w,data):
 from .settings import stopped
 stopped(agent,w);require(w['phase']=='ready' and not agent.busy,'Wait for provisioning and the current job to finish.',409)
 require(data.get('confirm') is True and type(data.get('enabled')) is bool and data.get('revision')==checksum(w.get('nwsync',{})),'Refresh and confirm the download settings.',409)
 base=origin(agent,data['origin']) if data.get('origin') else ''
 if data['enabled']:
  require(base,'Enter the address players can reach.')
  require(not ipaddress.ip_address(agent.config.get('console_listen','127.0.0.1')).is_loopback,'The console only listens on localhost. Run the installer with --listen followed by this host’s LAN address first.',409)
  files=sources(agent,w);previous=w.get('nwsync',{});needed=len(files)>1
  prepared=not needed or (previous.get('state')=='ready' and previous.get('hash') and previous.get('signature')==signature(files) and previous.get('fingerprint')==fingerprint(files) and (public(agent,w)/'manifests'/previous['hash']).is_file())
  if not prepared:require(agent.config.get('nwsync_image'),'Update the client to install its NWSync builder.',409)
 ns=w.setdefault('nwsync',{});ns.update(enabled=data['enabled'],origin=base);agent.write(w);publish_access(agent,w);agent.audit(w,'NWSync settings','Player downloads '+('enabled' if data['enabled'] else 'disabled'))
 if data['enabled']:
  if not needed:
   w['nwsync']={'enabled':True,'origin':base,'state':'not-needed','signature':signature(files)};agent.write(w);publish_access(agent,w)
  elif not prepared:return queue(agent,w,{'confirm':True,'revision':checksum(ns)})
 return {'ok':True,'message':'NWSync enabled. Downloads are ready for the next Start.' if data['enabled'] and needed else 'NWSync enabled. This module needs no HAK/TLK downloads.' if data['enabled'] else 'NWSync disabled. Prepared files are kept for reuse.'}

def build(agent,w,progress=lambda message:None):
 require(w.get('nwsync',{}).get('enabled'),'Enable NWSync in this server’s settings before rebuilding downloads.',409)
 require(agent.config.get('nwsync_image'),'Update the client to install its NWSync builder.',409)
 files=sources(agent,w);previous=dict(w.get('nwsync',{}));base=previous.get('origin',agent.config.get('nwsync_origin',''));enabled=previous.get('enabled',False)
 if len(files)==1:
  w['nwsync']={'state':'not-needed','enabled':enabled,'origin':base,'signature':signature(files)};agent.write(w);publish_access(agent,w);return
 require(shutil.disk_usage(agent.root).free>sum(p.stat().st_size for name,p in files.items() if not name.startswith('modules/'))+64*1024**2,'Insufficient free disk space to build player downloads.',409)
 stage=safe(agent.root,'nwsync-work/'+secrets.token_hex(16));stage.mkdir(parents=True);output=stage/'output';output.mkdir();inputs=stage/'input';inputs.mkdir();name='wkc-'+agent.config['id']+'-sync-'+stage.name[:10];created=False
 try:
  progress('Preparing NWSync player resources');before=fingerprint(files)
  for relative,source in files.items():
   target=safe(inputs,relative);target.parent.mkdir(parents=True,exist_ok=True);os.link(source,target)
  for folder in ('hak','tlk'):(inputs/folder).mkdir(exist_ok=True)
  group=int(hashlib.sha256((agent.config['id']+w['id']).encode()).hexdigest()[:7],16)+1
  host=Path(agent.config['host_data'])/stage.relative_to(agent.root)
  body={'Image':agent.config['nwsync_image'],'User':'1000:1000','Labels':{'worldkeeper.installation':agent.config['id'],'worldkeeper.nwsync':w['id']},'Cmd':['--no-latest','--compression=none','--group-id='+str(group),'--path=/input/hak','--path=/input/tlk','/output','/input/modules/'+w['config']['module']], 'HostConfig':{'NetworkMode':'none','ReadonlyRootfs':True,'CapDrop':['ALL'],'SecurityOpt':['no-new-privileges'],'Memory':1024**3,'MemorySwap':1024**3,'NanoCpus':1000000000,'PidsLimit':64,'Binds':[str(host/'input')+':/input:ro',str(host/'output')+':/output:rw'],'Tmpfs':{'/tmp':'rw,nosuid,noexec,size=64m,uid=1000,gid=1000'},'RestartPolicy':{'Name':'no'},'LogConfig':{'Type':'json-file','Config':{'max-size':'2m','max-file':'1'}}}}
  agent.docker.call('POST','/containers/create?name='+name,body);created=True;agent.docker.call('POST','/containers/'+name+'/start');progress('Building NWSync downloads; server-only module content is excluded')
  deadline=time.monotonic()+1800
  while time.monotonic()<deadline:
   info=agent.docker.inspect(name)
   if info and not info['State']['Running']:break
   time.sleep(.5)
  else:raise Fault('NWSync build exceeded 30 minutes.',409)
  require(info['State']['ExitCode']==0,'NWSync could not build these HAK/TLK files. Check their format and the 15 MiB resource limit. Player-file downloads are retained.',409)
  manifests=[p for p in (output/'manifests').glob('*') if re.fullmatch('[a-f0-9]{40}',p.name)]
  require(len(manifests)==1 and hashlib.sha1(manifests[0].read_bytes(),usedforsecurity=False).hexdigest()==manifests[0].name,'NWSync manifest verification failed.',409)
  require(fingerprint(files)==before,'Player content changed during the build. Rebuild downloads.',409)
  destination=public(agent,w);destination.mkdir(parents=True,exist_ok=True);total=0
  for source in sorted(output.rglob('*'),key=lambda p:p.parts[-2]=='manifests'):
   require(not source.is_symlink(),'Unsafe builder output.',409)
   if not source.is_file():continue
   relative=source.relative_to(output).as_posix()
   # JSON sidecars contain descriptions, not resources. Do not publish them.
   if re.fullmatch('manifests/[a-f0-9]{40}[.]json',relative):continue
   require(FILE.fullmatch(relative),'Unexpected builder output.',409)
   target=safe(destination,relative);target.parent.mkdir(parents=True,exist_ok=True)
   if relative.startswith('data/'):
    digest=hashlib.sha256(source.read_bytes()).hexdigest();shared=safe(agent.root,'nwsync-objects/'+digest[:2]+'/'+digest);shared.parent.mkdir(parents=True,exist_ok=True)
    if not shared.exists():os.replace(source,shared)
    else:require(hashlib.sha256(shared.read_bytes()).hexdigest()==digest,'Existing NWSync object is damaged.',409)
    if not target.exists():os.link(shared,target)
    else:require(hashlib.sha256(target.read_bytes()).hexdigest()==digest,'Immutable NWSync object changed.',409)
   elif not target.exists():os.replace(source,target)
   else:require(target.read_bytes()==source.read_bytes(),'Immutable manifest changed.',409)
   total+=target.stat().st_size
  w['nwsync']={'state':'ready','enabled':enabled,'origin':base,'hash':manifests[0].name,'built_at':time.time(),'bytes':total,'fingerprint':before,'signature':signature(files)};agent.write(w);publish_access(agent,w)
  agent.audit(w,'NWSync built','Published client resources; manifest '+w['nwsync']['hash'])
 finally:
  if created:
   try:agent.docker.call('DELETE','/containers/'+name+'?force=true')
   except Fault:pass
  shutil.rmtree(stage)

def queue(agent,w,data):
 from .settings import stopped
 from .access import ACTOR
 stopped(agent,w);require(w['phase']=='ready' and not agent.busy,'Wait for provisioning to finish.',409);require(data.get('confirm') is True and data.get('revision')==checksum(w.get('nwsync',{})),'Refresh and confirm publishing player downloads.',409)
 require(w.get('nwsync',{}).get('enabled'),'Enable NWSync in this server’s settings before rebuilding downloads.',409)
 job={'id':secrets.token_hex(16),'world':w['id'],'kind':'nwsync','state':'running','message':'Preparing player downloads','at':time.time(),'actor':{'subject':(ACTOR.get() or {}).get('subject','system')}}
 agent.busy=True;atomic_json(agent.root/'jobs'/(job['id']+'.json'),job)
 threading.Thread(target=run_job,args=(agent,job),daemon=True).start();return {'job':job['id'],'message':'Building downloads. Progress appears here and in provisioning history.'}

def run_job(agent,job):
 from .access import ACTOR
 token=ACTOR.set(job.get('actor'));w=agent.world(job['world'])
 try:
  w.setdefault('nwsync',{})['state']='building';agent.write(w);build(agent,w,lambda message:agent.progress(job,message))
  agent.progress(job,'Player downloads prepared.',state='complete',finished_at=time.time())
 except Exception as error:
  message=str(error) if isinstance(error,Fault) else 'NWSync build interrupted. Rebuild from the server’s NWSync section.'
  w.setdefault('nwsync',{}).update(state='failed',error=message);agent.write(w);agent.progress(job,message,state='failed')
 finally:agent.busy=False;ACTOR.reset(token)

def environment(agent,w,env):
 ns=w.get('nwsync',{})
 require(ns.get('state')!='building' or not agent.busy,'Wait for this server’s NWSync build.',409)
 if not ns.get('enabled'):return
 files=sources(agent,w)
 if len(files)==1:return
 require(ns.get('hash') and ns.get('fingerprint')==fingerprint(files),'Player content changed or has no manifest. Build NWSync downloads before starting.',409)
 base=origin(agent,ns.get('origin',''));require((public(agent,w)/'manifests'/ns['hash']).is_file(),'NWSync manifest is missing. Rebuild downloads.',409)
 publish_access(agent,w);env.update(NWN_NWSYNCURL=base+'/nwsync/'+w['id']+'/',NWN_NWSYNCHASH=ns['hash'])

def public_file(root,key,relative):
 ident(key);match=FILE.fullmatch(relative);require(match,'Not found.',404)
 if match.group(3):require(match.group(3).startswith(match.group(1)+match.group(2)),'Not found.',404)
 world=safe(root,key);require(read_json(safe(world,'enabled.json'),{}).get('enabled') is True,'Not found.',404)
 path=safe(world,relative);require(path.is_file(),'Not found.',404);return path

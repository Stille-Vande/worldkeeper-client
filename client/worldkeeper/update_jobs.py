"""Administrator-approved updates run in a separate, installation-scoped helper."""
import json,os,re,secrets,shutil,time
from pathlib import Path
from urllib.parse import urlencode
from .common import require,read_json
from . import release_io

ACTIVE={'queued','downloading','verifying','building','backing_up','installing','rolling_back'}
LABEL='worldkeeper.installation'

def root(agent):
 p=agent.root/'client-updates'
 require(not any(x.is_symlink() for x in (p,*p.parents)),'Unsafe update directory.')
 p.mkdir(mode=0o700,exist_ok=True);return p

def write(path,value):
 require(not path.is_symlink() and not path.parent.is_symlink(),'Unsafe update record.')
 tmp=path.with_name('.'+path.name+'.'+secrets.token_hex(6))
 try:
  with tmp.open('x') as out:
   os.fchmod(out.fileno(),0o600)
   if os.geteuid()==0:os.fchown(out.fileno(),1000,1000)
   json.dump(value,out);out.flush();os.fsync(out.fileno())
  os.replace(tmp,path)
  directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
  try:os.fsync(directory)
  finally:os.close(directory)
 finally:tmp.unlink(missing_ok=True)

def record(agent):
 p=root(agent)/'current.json'
 if not p.exists():return None
 require(not p.is_symlink() and p.stat().st_size<16384,'Invalid update record.')
 v=json.loads(p.read_text());require(isinstance(v,dict) and re.fullmatch('[a-f0-9]{32}',v.get('id','')),'Invalid update record.');return v

def status(agent):
 v=record(agent)
 if v and v['state'] in ACTIVE:
  container=agent.docker.inspect(v['container'])
  if container and container.get('Config',{}).get('Labels',{}).get(LABEL)!=agent.config['id']:raise ValueError('Updater ownership mismatch')
  if not container or (not container.get('State',{}).get('Running') and time.time()-v.get('updated_at',0)>15):
   v.update(state=('failed' if v['state'] in ('queued','downloading','verifying','building') else 'recovery_required'),message='The updater stopped before completion. Review the private update log on this host before retrying.',updated_at=time.time());write(root(agent)/'current.json',v)
 return {'job':v,'active':bool(v and v['state'] in ACTIVE)}

def guard(agent,action):
 v=record(agent)
 if v and v['state'] in ACTIVE|{'recovery_required'}:
  # Refresh stopped helper state, so a failed helper cannot lock out the host.
  current=status(agent)
  require(not (current['active'] or (current['job'] or {}).get('state')=='recovery_required') or action in ('update_status','overview','history','logs','details','auth_session','auth_status','auth_login','auth_logout','updates'),'A client update is in progress. Wait for it to finish.',409)

def blockers(agent):
 reasons=[]
 if agent.busy or getattr(agent,'transfer_active',False) or getattr(agent,'maintenance_mode',False):reasons.append('Wait for provisioning, transfers or maintenance to finish.')
 filters=json.dumps({'label':[LABEL+'='+agent.config['id'],'worldkeeper.world']})
 games=agent.docker.call('GET','/containers/json?'+urlencode({'filters':filters}))
 if games:reasons.append('Stop every running world before updating.')
 if not agent.config.get('updater_image'):reasons.append('Install the current client once from the GitHub checkout to enable the update button.')
 return reasons

def begin(agent,data):
 require(data.get('confirm') is True and set(data)<= {'confirm','version','sha256'},'Confirm this published update.')
 current=status(agent);require(not current['active'] and (current['job'] or {}).get('state')!='recovery_required','Another update is active or needs host recovery.',409)
 saved=read_json(agent.root/'release-check.json',{})
 require(not saved.get('error') and time.time()-saved.get('checked_at',0)<600 and saved.get('artifact'),'Check for updates again before installing.',409)
 info=release_io.metadata(saved['artifact'])
 require((data.get('version'),data.get('sha256'))==(info['version'],info['sha256']),'The release changed. Review it again.',409)
 require(release_io.version(info['version'])>release_io.version(agent.config['version']),'Only a newer published release can be installed.',409)
 reasons=blockers(agent);require(not reasons,' '.join(reasons),409)
 require(shutil.disk_usage(agent.root).free>=8*1024**3,'Keep at least 8 GiB free for the update build and recovery snapshot.',409)
 image=agent.config.get('updater_image');require(isinstance(image,str) and re.fullmatch('sha256:[a-f0-9]{64}',image),'The installed updater image is invalid.')
 host=Path(agent.config['host_data']);prefix=host.parent
 require(host.name=='data' and prefix.is_absolute() and str(prefix) not in ('/','/usr','/etc','/var','/home') and '..' not in prefix.parts and not any(c in str(prefix) for c in '\n\r\0:'),'Invalid installation location.')
 key=secrets.token_hex(16);folder=root(agent)/key;folder.mkdir(mode=0o700);name='wkc-'+agent.config['id']+'-update-'+key[:12]
 request={'id':key,'installation':agent.config['id'],'from_version':agent.config['version'],'release':info}
 write(folder/'request.json',request)
 row={'id':key,'container':name,'from_version':agent.config['version'],'version':info['version'],'state':'queued','message':'Starting the verified release updater.','created_at':time.time(),'updated_at':time.time()}
 body={'Image':image,'User':'0:0','Cmd':['python','-m','updater.runner','--prefix',str(prefix),'--job',key],
  'Labels':{LABEL:agent.config['id'],'worldkeeper.service':'updater','worldkeeper.update':key},
  'HostConfig':{'Binds':[str(prefix)+':'+str(prefix)+':rw','/var/run/docker.sock:/var/run/docker.sock:rw'],'NetworkMode':'host','ReadonlyRootfs':True,
   'CapDrop':['ALL'],'CapAdd':['CHOWN','DAC_OVERRIDE','FOWNER'],'SecurityOpt':['no-new-privileges:true'],
   'Tmpfs':{'/tmp':'rw,noexec,nosuid,size=256m','/run/worldkeeper-verifier':'rw,exec,nosuid,size=128m,mode=700'},'Memory':1024**3,'PidsLimit':256,'RestartPolicy':{'Name':'no'},'LogConfig':{'Type':'json-file','Config':{'max-size':'5m','max-file':'2'}}}}
 agent.docker.call('POST','/containers/create?'+urlencode({'name':name}),body)
 write(root(agent)/'current.json',row)
 try:agent.docker.call('POST','/containers/'+name+'/start')
 except Exception:
  row.update(state='failed',message='The updater could not start. Existing services were not changed.');write(root(agent)/'current.json',row);raise
 agent.audit(None,'Client update requested','Published release '+info['version']);return {'job':row,'active':True}

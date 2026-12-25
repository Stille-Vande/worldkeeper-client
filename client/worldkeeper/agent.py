"""Private local worker: fixed operations on this installation's containers only."""
import contextvars,collections,hashlib,http.server,json,os,re,secrets,shutil,socket,socketserver,struct,threading,time
from pathlib import Path
from urllib.parse import urlencode
from .common import json_paths,remove_json,json_exists,json_mtime,purge_json,Fault,require,atomic_json,read_json,ident,safe,checksum
from .docker_api import Docker
from .downloads import Repository,validate_manifest
from . import settings as game_settings,library,admin,updates,local_modules,managed_database,access,nwsync,security,transfers,update_jobs,plugins as nwnx_plugins

VERSION='0.9.7';LABEL='worldkeeper.installation'
CPU_SLEEP='server.tweaks.power-saving.clients-required-to-disable'
BASELINE={CPU_SLEEP:255,'server.tweaks.use-threaded-timers':False,'server.tweaks.2da-engine-cache-size':1000,'server.tweaks.2da-user-cache-size':1000,'server.vault.backup-server-characters':True,'server.autosave.enabled':False,'server.autosave.interval':0,'taskmanager.threadpool.max-size':2}
CORE={'max_players':(1,96),'pvp':(0,2),'difficulty':(1,4),'min_level':(1,40),'max_level':(1,40)}
def validate_plugins(plugins):
 require(isinstance(plugins,(list,dict)) and len(plugins)<=100,'Invalid required plugins.')
 for plugin in plugins:
  require(isinstance(plugin,str) and re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,63}',plugin),'Invalid required plugin.')
  if isinstance(plugins,dict):
   settings=plugins[plugin];require(isinstance(settings,dict) and set(settings)=={'log_level'} and type(settings['log_level']) is int and 0<=settings['log_level']<=7,'Invalid plugin log level.')
class Agent:
 def __init__(self,root=None,docker=None):
  self.root=Path(root or os.environ.get('WORLDKEEPER_DATA','/data'));self.config=read_json(self.root/'installation.json');require(self.config,'Installation configuration is missing.',503)
  self.docker=docker or Docker();self.lock=threading.RLock();self.database_lock=threading.RLock();self.update_lock=threading.Lock();self.busy=False;self.live_cache={}
  self.repo=Repository(self.root/'cache',lambda:library.catalogs(self))
  self.profiles=read_json(Path(__file__).with_name('runtime_profiles.json'),{})
  for name in ('worlds','instances','plans','jobs','history','local-modules','public-nwsync'): (self.root/name).mkdir(parents=True,exist_ok=True)
  from . import state_store
  self.store=state_store.install(self) if self.config.get('state_backend')=='mariadb' else None
  # Discard obsolete remote repository credentials; downloads are public.
  for retired in ('repository.json','connection-pending.json'):remove_json(self.root/retired)
  if self.config.get('edge_image'):security.write(security.root(self)/'nginx.conf',security.configuration(security.policy(self)))
  for temporary in (self.root/'local-modules').glob('.extract-*'):
   if re.fullmatch('[.]extract-[a-f0-9]{32}',temporary.name):safe(self.root,'local-modules/'+temporary.name).unlink(missing_ok=True)
  for path in json_paths(self.root/'local-modules','*/record.json'):
   row=read_json(path)
   if row['state']=='processing':row.update(state='interrupted',message='Import interrupted. Retry indexing to continue.');local_modules.write(self,row)
  for p in json_paths(self.root/'jobs','*.json'):
   job=read_json(p)
   if job['state']=='running':job.update(state='interrupted',message='The worker restarted. Retry resumes verified downloads.');atomic_json(p,job)
  for p in json_paths(self.root/'transfers','*.json'):
   row=read_json(p)
   if row['state']=='running':transfers.save(self,row,state='failed',message='Transfer interrupted by a restart. Original worlds and the uploaded archive are retained.')
  for p in json_paths(self.root/'worlds','*.json'):
   admin.recover_progress(self,p.stem);game_settings.recover(self,p.stem);w=read_json(p)
   if self.config.get('single_game_port') and w['port']!=5121:w['port']=5121;self.write(w)
   if w.get('database_configured') and w['phase']!='archived':
    try:self.ensure_database_relay(w)
    except Exception:pass
 def world(self,key):
  ident(key);admin.recover_progress(self,key);game_settings.recover(self,key);w=read_json(self.root/'worlds'/(key+'.json'));require(w and w['id']==key,'Server not found.',404);return w
 def write(self,w):atomic_json(self.root/'worlds'/(w['id']+'.json'),w)
 def audit(self,w,action,detail):
  record={'id':str(time.time_ns())+'-'+secrets.token_hex(4),'at':time.time(),'world':w['id'] if w else None,'name':w['name'] if w else 'Local installation','action':action,'detail':detail[:1000],'actor':(access.ACTOR.get() or {}).get('subject','system')}
  atomic_json(self.root/'history'/(record['id']+'.json'),record)
  for path in sorted(json_paths(self.root/'history','*.json'))[:-1000]:remove_json(path)
 def name(self,w):return 'wkc-'+self.config['id']+'-'+w['id']
 def engine(self,w):
  e=self.docker.inspect(self.name(w))
  if e:require(e.get('Config',{}).get('Labels',{}).get(LABEL)==self.config['id'] and e['Config']['Labels'].get('worldkeeper.world')==w['id'],'Container ownership does not match this installation.',409)
  return e
 def live(self,w):
  e=self.engine(w)
  if not e or not e['State']['Running']:return {'players':0}
  if not w['config'].get('nwnx_enabled',True):return {'players':None}
  try:return {'players':len(self.docker.bridge(self.name(w),'status')['players'])}
  except Fault:return {'players':None}
 def capacity(self,excluding=None):
  allowed=sorted(os.sched_getaffinity(0));cores={}
  known=read_json(self.root/'engine-cpus.json',{})
  if known.get('expires',0)>time.time():allowed=[cpu for cpu in allowed if cpu in known['cpus']]
  for cpu in allowed:
   base=Path('/sys/devices/system/cpu')/('cpu'+str(cpu))/'topology'
   key=((base/'physical_package_id').read_text().strip(),(base/'core_id').read_text().strip()) if base.exists() else ('0',str(cpu));cores.setdefault(key,[]).append(cpu)
  groups=list(cores.values());reserve=min(2,max(0,len(groups)-1));available=groups[reserve:];used=set();memory=0;ports=set()
  for p in json_paths(self.root/'worlds','*.json'):
   w=read_json(p)
   if w['id']==excluding or w['phase']=='archived':continue
   if self.config.get('single_game_port'):
    engine=self.engine(w)
    if not engine or not engine['State']['Running']:continue
   used.update(w['cpus']);memory+=w['memory_gib'];ports.add(w['port'])
  # Respect allocations belonging to other containers as well. Only resource
  # fields are used; no other installation's configuration or files are exposed.
  for c in self.docker.call('GET','/containers/json?all=1') or []:
   if c.get('Labels',{}).get(LABEL)==self.config['id'] and c.get('Labels',{}).get('worldkeeper.world')==excluding:continue
   ports.update(p['PublicPort'] for p in c.get('Ports',[]) if p.get('Type')=='udp' and 'PublicPort' in p)
   if c.get('Labels',{}).get(LABEL)==self.config['id']:
    if c.get('Labels',{}).get('worldkeeper.service')=='mariadb':memory+=1
    continue
   resource=(self.docker.inspect(c['Id']) or {}).get('HostConfig',{})
   for span in resource.get('CpusetCpus','').split(','):
    if not span:continue
    ends=span.split('-');used.update(range(int(ends[0]),int(ends[-1])+1))
   memory+=resource.get('Memory',0)/1024**3
  mem={line.split(':')[0]:int(line.split()[1])*1024 for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith(('MemTotal:','MemAvailable:'))}
  return {'core_slots':[g for g in available if not used.intersection(g)],'reserved_system_cores':reserve,'memory_available_gib':int(max(0,min(mem['MemAvailable']//1024**3-1,mem['MemTotal']//1024**3-memory-2))),'next_port':5121 if self.config.get('single_game_port') else next((p for p in range(5121,6000) if p not in ports),None),'used_ports':sorted(ports)}
 def overview(self):
  worlds=[]
  for p in sorted(json_paths(self.root/'worlds','*.json')):
   w=read_json(p);e=self.engine(w);row={k:w.get(k) for k in ('id','name','edition','port','cpus','memory_gib','phase','config','database')};row['config']={k:v for k,v in row['config'].items() if k not in ('player_password','dm_password','admin_password')};row['state']=e['State']['Status'] if e else 'stopped';row['database_configured']=bool(w.get('database_configured'));worlds.append(row)
  jobs=[read_json(p) for p in sorted(json_paths(self.root/'jobs','*.json'),key=json_mtime,reverse=True)[:100]]
  for j in jobs:j.pop('plan',None)
  return {'version':VERSION,'worlds':worlds,'jobs':jobs,'capacity':self.capacity(),'repository':{'public':True,'authentication_required':False},'catalogs':library.catalogs(self),'busy':self.busy,'favorite_count':len(library.favorite_list(self)['entries'])}
 def plan(self,data):
  require(set(data)<={'edition','name','memory_gib','port','cpus','public_server'},'Unknown provisioning option.')
  edition=data.get('edition');require(isinstance(edition,str) and re.fullmatch('(edition:[a-z0-9][a-z0-9-]{1,95}|local:[a-f0-9]{32})',edition),'Choose a prepared edition or a reviewed local module.')
  result=local_modules.manifest(self,edition.split(':',1)[1]) if edition.startswith('local:') else self.repo.request('/v1/manifest?'+urlencode({'id':edition,'audience':'server'}));manifest=validate_manifest(result);req=manifest['requirements'];cap=self.capacity()
  validate_plugins(req.get('plugins',[]))
  runtime=req.get('runtime_profile');require(not runtime or runtime in self.profiles,'This edition needs a runtime not included in this client.')
  name=data.get('name') or library.provisioning_defaults(self,{'edition':edition})['name']
  require(isinstance(name,str) and 1<=len(name)<=64 and all(ord(c)>=32 for c in name),'Use a server name of 1–64 characters.')
  database_overhead=1 if req['database']=='mariadb' and not managed_database.engine(self) else 0
  memory=data.get('memory_gib',max(2,req['memory_gib']));require(type(memory) is int and req['memory_gib']<=memory<=cap['memory_available_gib']-database_overhead,'Insufficient RAM for the world and its private database.')
  cpus=data.get('cpus') or (cap['core_slots'][0] if cap['core_slots'] else None);require(cpus in cap['core_slots'],'No unallocated CPU core is available.')
  port=data.get('port') or cap['next_port'];require(type(port) is int and (port==5121 if self.config.get('single_game_port') else 1024<=port<=65535 and port not in cap['used_ports']),'This installation uses UDP 5121 for one active world at a time.')
  public=data.get('public_server',False);require(type(public) is bool,'Invalid public-listing option.')
  required=manifest['bytes']*3+1024**3;require(shutil.disk_usage(self.root).free>required,'Insufficient disk space for downloads, the independent server copy and player resources.')
  key=re.sub('[^a-z0-9]+','-',name.lower()).strip('-')[:30];key=(key if key and key[0].isalpha() else 'world')+'-'+secrets.token_hex(3)
  proof=secrets.token_hex(16);plan={'id':key,'name':name,'edition':edition,'port':port,'cpus':cpus,'memory_gib':memory,'public_server':public,'manifest':result,'expires':time.time()+600}
  atomic_json(self.root/'plans'/(proof+'.json'),plan)
  return {'proof':proof,'id':key,'name':name,'edition':edition,'port':port,'cpus':cpus,'memory_gib':memory,'public_server':public,'files':len(manifest['files']),'bytes':manifest['bytes'],'database':('private MariaDB (shared locally)' if req['database']=='mariadb' else req['database']),'requirements':req.get('installation_notes',[]),'player_files':('/api/local-player-files/'+key) if edition.startswith('local:') else 'https://nwn.dungeon-master.ai/repository/downloads?'+urlencode({'id':edition,'audience':'client'}),'message':'Provisioning downloads and prepares the server. Start it separately when ready.'}
 def provision(self,data):
  proof=data.get('proof');require(data.get('confirm') is True and isinstance(proof,str) and re.fullmatch('[a-f0-9]{32}',proof),'Confirm the reviewed deployment.')
  with self.lock:
   require(not self.busy,'Another provisioning job is in progress.',409);path=self.root/'plans'/(proof+'.json');plan=read_json(path);require(plan and plan['expires']>time.time(),'Review expired. Prepare a new review.',409)
   require(plan.get('kind','provision')=='provision','This is not a provisioning review.')
   cap=self.capacity();overhead=1 if plan['manifest']['manifest']['requirements']['database']=='mariadb' and not managed_database.engine(self) else 0
   require(plan['cpus'] in cap['core_slots'] and (self.config.get('single_game_port') or plan['port'] not in cap['used_ports']) and plan['memory_gib']+overhead<=cap['memory_available_gib'],'Capacity changed. Review again.',409)
   job={'id':secrets.token_hex(16),'world':plan['id'],'state':'running','message':'Preparing deployment','at':time.time(),'plan':plan};self.busy=True;remove_json(path);atomic_json(self.root/'jobs'/(job['id']+'.json'),job)
   threading.Thread(target=contextvars.copy_context().run,args=(self.install,job),daemon=True).start();return {'job':job['id']}
 def progress(self,job,message,**values):job.update(message=message,updated_at=time.time(),**values);atomic_json(self.root/'jobs'/(job['id']+'.json'),job)
 def install(self,job):
  try:
   plan=job['plan'];manifest=validate_manifest(plan['manifest']);key=plan['id'];req=manifest['requirements'];home=safe(self.root,'instances/'+key+'/home');home.mkdir(parents=True,exist_ok=True)
   w=read_json(self.root/'worlds'/(key+'.json'))
   if not w:
    config=dict(req['config']);config.update(public_server=plan['public_server'],server_name=plan['name'],player_password='',dm_password=secrets.token_urlsafe(18),admin_password=secrets.token_urlsafe(24))
    w={k:plan[k] for k in ('id','name','edition','port','cpus','memory_gib')};w.update(config=config,baseline=dict(config),database=req['database'],plugins=req['plugins'],runtime_profile=req.get('runtime_profile'),phase='preparing',job=job['id']);self.write(w)
   require(w['job']==job['id'] and w['phase'] in ('preparing','failed'),'This retry cannot overwrite a provisioned world.',409)
   for index,info in enumerate(manifest['files']):
    self.progress(job,('Installing local file ' if plan['edition'].startswith('local:') else 'Downloading ')+info['path'],file=index+1,files=len(manifest['files']))
    asset=local_modules.asset(self,info) if plan['edition'].startswith('local:') else self.repo.fetch(info);target=safe(home,info['path']);target.parent.mkdir(parents=True,exist_ok=True);tmp=target.with_name('.'+target.name+'.install');shutil.copyfile(asset,tmp);os.chmod(tmp,0o600);os.replace(tmp,target)
   self.prepare_settings(w);atomic_json(self.root/'instances'/key/'manifest.json',plan['manifest'])
   if w['database']=='mariadb' and not w.get('database_configured'):
    self.progress(job,'Preparing the private world database');managed_database.prepare(self,w)
   w['phase']='ready';self.write(w);self.audit(w,'Provisioned','Prepared edition installed; server remains stopped.')
   self.progress(job,'Server prepared. Use Start when ready.',state='complete',finished_at=time.time())
  except Exception as error:
   try:
    w=self.world(job['world']);w['phase']='failed';self.write(w)
   except Fault:pass
   self.progress(job,str(error) if isinstance(error,Fault) else 'Provisioning interrupted. Retry resumes the saved files.',state='failed')
   self.audit(None,'Provisioning failed','Job '+job['id']+'; error type '+type(error).__name__)
  finally:self.busy=False
 def retry(self,data):
  key=data.get('job');require(isinstance(key,str) and re.fullmatch('[a-f0-9]{32}',key),'Invalid job.')
  with self.lock:
   require(not self.busy,'Another provisioning job is running.',409);job=read_json(self.root/'jobs'/(key+'.json'));require(job and job['state'] in ('failed','interrupted'),'This job cannot be retried.',409)
   if job.get('plan',{}).get('edition','').startswith('edition:') and not all(library.catalogs(self).values()):self.repo.request('/v1/entry?'+urlencode({'id':job['plan']['edition']}))
   if job.get('kind')=='nwsync':
    w=self.world(job['world']);require(w['phase']=='ready' and w.get('nwsync',{}).get('enabled'),'Enable NWSync in this server’s settings before rebuilding downloads.',409)
   job['state']='running';self.busy=True;self.progress(job,'Resuming deployment');threading.Thread(target=contextvars.copy_context().run,args=((nwsync.run_job,self,job) if job.get('kind')=='nwsync' else (self.install,job)),daemon=True).start();return {'job':key}
 def prepare_settings(self,w):
  return game_settings.prepare(self,w)
 def start(self,w):
  validate_plugins(w['plugins'])
  require(w['phase']=='ready','Finish provisioning before starting.',409);old=self.engine(w);require(not old or not old['State']['Running'],'Server is already running.',409)
  if self.config.get('single_game_port'):
   require(w['port']==5121,'This installation uses UDP 5121 only.',409)
   for c in self.docker.call('GET','/containers/json?all=1') or []:
    if c.get('State') not in ('running','restarting','paused'):continue
    require(not (c.get('Labels',{}).get(LABEL)==self.config['id'] and c.get('Labels',{}).get('worldkeeper.world')),'Stop the active world before starting another. They share UDP 5121.',409)
    require(not any(p.get('Type')=='udp' and p.get('PublicPort')==5121 for p in c.get('Ports',[])),'UDP 5121 is already in use.',409)
   cap=self.capacity(excluding=w['id']);require(w['cpus'] in cap['core_slots'] and w['memory_gib']<=cap['memory_available_gib'],'Available resources changed. Review this server’s allocation before starting.',409)
  require(w['database']!='mariadb' or w.get('database_configured'),'Finish preparing the database connection before starting this edition.',409)
  native=self.prepare_settings(w);c=w['config'];env={'NWNX_ENABLED':str(c.get('nwnx_enabled',True)).lower(),'NWN_PORT':str(w['port']),'NWN_SERVERNAME':c['server_name'],'NWN_MODULE':c['module'][:-4],'NWN_PUBLICSERVER':str(int(c['public_server'])),'NWN_MAXCLIENTS':str(c['max_players']),'NWN_PVP':str(c['pvp']),'NWN_DIFFICULTY':str(c['difficulty']),'NWN_MINLEVEL':str(c['min_level']),'NWN_MAXLEVEL':str(c['max_level']),'NWN_ELC':str(int(c['enforce_legal'])),'NWN_ILR':str(int(c['item_level'])),'NWN_DMPASSWORD':c['dm_password'],'NWN_ADMINPASSWORD':c['admin_password'],'NWN_PLAYERPASSWORD':c.get('player_password',''),'NWN_AUTOSAVEINTERVAL':'0','NWN_RELOADWHENEMPTY':'0'}
  env.update({name:str(int(native[key])) for key,name in game_settings.LAUNCH.items()})
  env.update(self.profiles.get(w.get('runtime_profile'),{}))
  nwsync.environment(self,w,env)
  for plugin in w['plugins']:
   require(re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,63}',plugin),'Invalid required plugin.');env['NWNX_'+plugin.upper()+'_SKIP']='n'
   if isinstance(w['plugins'],dict):env['NWNX_'+plugin.upper()+'_LOG_LEVEL']=str(w['plugins'][plugin]['log_level'])
  binds=[str(Path(self.config['host_data'])/'instances'/w['id']/'home')+':/nwn/home:rw']
  if w['database']=='mariadb':self.database_environment(w,env,binds)
  nwnx_plugins.environment(self,w,env)
  port=str(w['port'])+'/udp'
  body={'Image':self.config['engine_image'],'Env':[k+'='+v for k,v in env.items()],'OpenStdin':True,'StdinOnce':False,'Labels':{LABEL:self.config['id'],'worldkeeper.world':w['id']},'ExposedPorts':{port:{}},'HostConfig':{'NetworkMode':self.config['network'],'CpusetCpus':','.join(map(str,w['cpus'])),'Memory':w['memory_gib']*1024**3,'MemorySwap':w['memory_gib']*1024**3,'PidsLimit':128,'ReadonlyRootfs':True,'CapDrop':['ALL'],'SecurityOpt':['no-new-privileges'],'Binds':binds,'Tmpfs':{'/tmp':'rw,nosuid,noexec,size=128m,uid=1000,gid=1000'},'PortBindings':{port:[{'HostIp':'0.0.0.0','HostPort':str(w['port'])}]},'RestartPolicy':{'Name':'unless-stopped'},'LogConfig':{'Type':'json-file','Config':{'max-size':'10m','max-file':'3'}}}}
  if old:self.docker.call('DELETE','/containers/'+self.name(w))
  try:self.docker.call('POST','/containers/create?name='+self.name(w),body)
  except Fault as error:
   if hasattr(error,'available_cpus'):atomic_json(self.root/'engine-cpus.json',{'cpus':error.available_cpus,'expires':time.time()+3600})
   raise
  self.docker.call('POST','/containers/'+self.name(w)+'/start');return {'ok':True,'message':'Server is starting.'}
 def stop(self,w,acknowledge=False):
  e=self.engine(w)
  if not e or not e['State']['Running']:return {'ok':True,'message':'Server is stopped.'}
  live=self.live(w);require(live['players']==0 or acknowledge,'Players may be connected. Confirm the interruption to stop.',409)
  if w['config'].get('nwnx_enabled',True):
   try:self.docker.bridge(self.name(w),'save')
   except Fault:require(acknowledge,'Could not confirm character saving. Review before stopping.',409)
  self.docker.call('POST','/containers/'+self.name(w)+'/stop?t=30',timeout=40);return {'ok':True,'message':'Server stopped.'}
 def settings(self,w,data):
  return game_settings.change(self,w,data,apply=True)
 def configure_database(self,w,data):
  import pymysql
  from .database_seed import validate_seed
  require(w['database']=='mariadb','This edition uses native persistence.');require(w.get('database_provider')!='managed','This world uses its managed private database.',409)
  e=self.engine(w);require(not e or not e['State']['Running'],'Stop the server before changing its database.',409)
  require(set(data)<={'id','host','port','database','username','password','ca_pem','initialize_seed','confirm'} and data.get('confirm') is True,'Review and confirm the database connection.')
  host=data.get('host');port=data.get('port',3306);schema=data.get('database');user=data.get('username');password=data.get('password')
  require(isinstance(host,str) and re.fullmatch('[A-Za-z0-9.:-]{1,253}',host) and type(port) is int and 1<=port<=65535,'Invalid database host or port.')
  require(isinstance(schema,str) and re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,63}',schema) and isinstance(user,str) and re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,63}',user),'Use a dedicated database and account.')
  require(isinstance(password,str) and 0<len(password)<=256,'Enter the database password.')
  pem=data.get('ca_pem','');require(isinstance(pem,str) and len(pem)<=32768 and (not pem or '-----BEGIN CERTIFICATE-----' in pem),'Invalid CA certificate.')
  folder=self.root/'instances'/w['id'];ca=folder/('database-ca-'+secrets.token_hex(8)+'.pem')
  if pem:ca.write_text(pem);ca.chmod(0o600)
  settings={'host':host,'port':port,'database':schema,'user':user,'password':password,'ssl_ca':str(ca) if pem else None,'ssl_verify_cert':True,'ssl_verify_identity':True,'charset':'utf8mb4','autocommit':True,'connect_timeout':8,'read_timeout':30,'write_timeout':30}
  seed_path=safe(folder,'home/worldkeeper/database-seed.json');receipt=read_json(folder/'database-seed-receipt.json',{})
  try:
   with pymysql.connect(**settings) as conn:
    with conn.cursor() as cur:
     cur.execute("SHOW SESSION STATUS LIKE 'Ssl_cipher'");require(bool(cur.fetchone()[1]),'The database connection did not negotiate TLS.')
     if seed_path.exists():
      manifest=validate_manifest(read_json(folder/'manifest.json'));expected=next((f for f in manifest['files'] if f['path']=='worldkeeper/database-seed.json'),None)
      require(expected and self.repo.verified(seed_path,expected),'The clean database seed changed after provisioning. Restore the pinned seed before initialization.',409)
      seed=validate_seed(read_json(seed_path));pin=checksum(seed);target={'host':host,'port':port,'database':schema,'seed':pin}
      require(data.get('initialize_seed') is True,'Confirm initializing the template database.')
      cur.execute('SHOW TABLES');tables=cur.fetchall()
      require(not tables or receipt.get('target')==target,'Use a new empty database; existing tables will not be overwritten.',409)
      atomic_json(folder/'database-seed-receipt.json',{'target':target,'state':'initializing'})
      for table in seed['tables']:
       cur.execute(table['create'])
       if table['rows']:cur.executemany('INSERT IGNORE INTO `'+table['name']+'` ('+','.join('`'+c+'`' for c in table['columns'])+') VALUES ('+','.join(['%s']*len(table['columns']))+')',table['rows'])
      atomic_json(folder/'database-seed-receipt.json',{'target':target,'state':'complete'})
  except pymysql.MySQLError:raise Fault('Database setup failed. Check the host, restricted account, empty schema and trusted CA; TLS verification is required.',409) from None
  atomic_json(folder/'database.json',{'host':host,'port':port,'database':schema,'username':user,'password':password,'ca':str(ca) if pem else None});w['database_configured']=True;self.write(w)
  from .mariadb_relay import _instances
  previous=_instances.pop(str(self.root/'database-sockets'/w['id']),None)
  if previous:previous.stop(w['id']);previous.loop.call_soon_threadsafe(previous.loop.stop)
  self.ensure_database_relay(w);return {'ok':True,'message':'Database configured with verified TLS.'}
 def ensure_database_relay(self,w):
  if w.get('database_provider')=='managed':return managed_database.relay(self,w)
  from .mariadb_relay import get
  c=read_json(self.root/'instances'/w['id']/'database.json');require(c,'Configure the database connection first.')
  root=self.root/'database-sockets'/w['id'];relay=get(root,{'host':c['host'],'port':c['port'],'ca':c['ca']},lambda key:key==w['id'],lambda key,user:key==w['id'] and user==c['username']);relay.ensure(w['id']);return c
 def database_environment(self,w,env,binds):
  if w.get('database_provider')=='managed':managed_database.ensure(self)
  c=self.ensure_database_relay(w)
  socket_root='db-links' if w.get('database_provider')=='managed' else 'database-sockets'
  binds.append(str(Path(self.config['host_data'])/socket_root/w['id']/w['id'])+':/run/mysqld:ro')
  env.update({'NWNX_SQL_SKIP':'n','NWNX_SQL_LOG_LEVEL':'4','NWNX_SQL_TYPE':'MYSQL','NWNX_SQL_HOST':'localhost','NWNX_SQL_PORT':'0','NWNX_SQL_DATABASE':c['database'],'NWNX_SQL_USERNAME':c['username'],'NWNX_SQL_PASSWORD':c['password'],'NWNX_SQL_CHARACTER_SET':'utf8mb4'})
 def authorized(self,action,data,token):
  if action=='updates':
   with self.lock:
    _,actor=access.session(self,token);access.check(self,actor,action,data)
   value=updates.check(self,VERSION,data.get('force') in (True,'true','1'))
   with self.lock:
    value.update(update_jobs.status(self));value['blockers']=update_jobs.blockers(self)
   with self.lock:
    _,actor=access.session(self,token);access.check(self,actor,action,data)
    return access.filter_result(self,actor,action,value)
  with self.lock:
   update_jobs.guard(self,action)
   if action in ('auth_status','auth_setup_start','auth_setup','auth_session','auth_logout','auth_login'):return access.authenticate(self,action,data,token)
   _,actor=access.session(self,token);access.check(self,actor,action,data);context=access.ACTOR.set(actor)
   try:
    if action=='password_change':return access.change_password(self,actor,data)
    if action=='users':return access.listing(self)
    if action=='user_save':return access.save(self,actor,data)
    if action=='user_revoke_sessions':return access.revoke(self,data)
    if action=='management_status':return self.store.status() if self.store else {'backend':'Legacy files'}
    return access.filter_result(self,actor,action,self.dispatch(action,data))
   finally:access.ACTOR.reset(context)
 def authorize_stream(self,action,data,token):
  update_jobs.guard(self,action)
  _,actor=access.session(self,token);access.check(self,actor,action,data);return actor
 def dispatch(self,action,data):
  update_jobs.guard(self,action)
  if action=='update_status':return update_jobs.status(self)
  if action=='update_install':return update_jobs.begin(self,data)
  if getattr(self,'transfer_active',False):
   require(action in ('overview','transfer_list','transfer_status','details','logs','history','favorites','database_status','nwsync_status','plugins','native_settings','settings_history','players','backups','downloads','local_list','local_detail','encryption_status'),'Wait for the world transfer to finish.',409)
  if action.startswith('transfer_'):return transfers.dispatch(self,action,data)
  if action=='encryption_status':return security.status(self)
  if action=='encryption_save':return security.change(self,data)
  if action=='catalogs_save':
   with self.lock:return library.save_catalogs(self,data)
  if action=='database_status':return managed_database.status(self)
  if action=='database_initialize':
   require(data.get('confirm') is True,'Confirm initializing private MariaDB.')
   with self.lock:return managed_database.start_async(self)
  if action.startswith('local_'):
   with self.lock:
    actions={'local_list':lambda:local_modules.listing(self),'local_detail':lambda:local_modules.detail(self,data),'local_create':lambda:local_modules.create(self,data),'local_upload_begin':lambda:local_modules.begin_upload(self,data),'local_upload_check':lambda:local_modules.check_upload(self,data),'local_draft':lambda:local_modules.save_draft(self,data),'local_preview':lambda:local_modules.preview(self,data),'local_scan':lambda:local_modules.scan(self,data),'local_finalize':lambda:local_modules.finalize(self,data),'local_remove':lambda:local_modules.remove(self,data),'local_favorite':lambda:local_modules.favorite(self,data),'local_drop_upload':lambda:local_modules.drop_upload(self,data)}
    require(action in actions,'Unknown local import action.',404);return actions[action]()
  if action=='overview':return self.overview()
  if action=='updates':return updates.check(self,VERSION,data.get('force') in (True,'true','1'))
  if action=='favorites':return library.favorite_list(self)
  if action=='downloads':return library.cache_inventory(self)[0]
  if action=='history':
   query=data.get('q','');require(isinstance(query,str) and len(query)<=200,'Search is too long.')
   rows=[read_json(p) for p in sorted(json_paths(self.root/'history','*.json'),reverse=True)]
   return {'entries':[r for r in rows if (not data.get('id') or r['world']==data['id']) and query.casefold() in (r['name']+' '+r['action']+' '+r['detail']).casefold()][:100]}
  if action in ('favorite','cache_prune'):
   with self.lock:return library.favorite(self,data) if action=='favorite' else library.prune(self,data)
  if action=='edition_defaults':return library.provisioning_defaults(self,data)
  if action=='plan':return self.plan(data)
  if action=='provision':return self.provision(data)
  if action=='retry':return self.retry(data)
  with self.lock:
   w=self.world(data.get('id'))
   if action=='nwsync_status':return nwsync.status(self,w)
   if action=='nwsync_settings':return nwsync.configure(self,w,data)
   if action=='nwsync_build':return nwsync.queue(self,w,data)
   if action in ('start','stop','restart'):
    if action=='start':result=self.start(w)
    elif action=='stop':result=self.stop(w,data.get('acknowledge') is True)
    else:self.stop(w,data.get('acknowledge') is True);result=self.start(w)
    self.audit(w,action.capitalize(),'Server lifecycle action completed.');return result
   if action=='plugins':return nwnx_plugins.listing(self,w)
   if action=='plugins_save':return nwnx_plugins.change(self,w,data)
   if action=='native_settings':return game_settings.listing(self,w)
   if action=='settings_preview':return game_settings.change(self,w,data)
   if action in ('settings','settings_apply'):return game_settings.change(self,w,data,apply=True)
   if action=='reset_settings':return game_settings.change(self,w,data|{'reset':True},apply=True)
   if action=='settings_history':return game_settings.history(self,w)
   if action=='players':return admin.players(self,w)
   if action in ('broadcast','save_players','kick'):return admin.player_action(self,w,action,data)
   if action=='credentials':return admin.credentials(self,w,data)
   if action=='allocation':return admin.allocation(self,w,data)
   if action=='archive':return library.archive(self,w,data)
   if action=='restore_preview':return library.restore_preview(self,w,data)
   if action=='restore':return library.restore(self,w,data)
   if action=='delete_instance':return library.delete(self,w,data)
   if action=='backups':return admin.backup_list(self,w)
   if action=='backup_create':return admin.backup_create(self,w,data)
   if action=='backup_restore':return admin.backup_restore(self,w,data)
   if action=='backup_delete':return admin.backup_delete(self,w,data)
   if action=='chapter':
    game_settings.stopped(self,w);require(data.get('confirm') is True,'Confirm changing the chapter.')
    manifest=read_json(safe(self.root,'instances/'+w['id']+'/manifest.json'))['manifest'];allowed=[f['path'][8:] for f in manifest['files'] if f['path'].startswith('modules/')]
    require(data.get('module') in allowed,'Choose a chapter from this edition.');w['config']['module']=data['module'];self.write(w);self.audit(w,'Chapter changed',data['module']);return {'ok':True}
   if action=='logs':
    require(self.engine(w),'Server has not been started.');text=self.docker.logs(self.name(w),tail=200)
    for key in ('dm_password','admin_password','player_password'):
     if w['config'].get(key):text=text.replace(w['config'][key],'[redacted]')
    database=read_json(self.root/'instances'/w['id']/'database.json',{})
    if database.get('password'):text=text.replace(database['password'],'[redacted]')
    return {'text':text[-32768:]}
   if action=='details':
    m=read_json(safe(self.root,'instances/'+w['id']+'/manifest.json'),{}).get('manifest',{});engine=self.engine(w)
    config={k:v for k,v in w['config'].items() if k not in ('player_password','dm_password','admin_password')}
    return {'world':{k:w.get(k) for k in ('id','name','edition','phase','cpus','memory_gib','port')}|{'config':config,'state':engine['State']['Status'] if engine else 'stopped'},'revision':checksum(w),'modules':[f['path'][8:] for f in m.get('files',[]) if f['path'].startswith('modules/')],'players':self.live(w)['players'],'player_password_set':bool(w['config'].get('player_password')),'player_files':('/api/local-player-files/'+w['id']) if w['edition'].startswith('local:') else 'https://nwn.dungeon-master.ai/repository/downloads?'+urlencode({'id':w['edition'],'audience':'client'}),'database':w['database'],'database_provider':w.get('database_provider','external' if w['database']=='mariadb' else 'native'),'database_configured':bool(w.get('database_configured')),'plugins':list(w['plugins']),'capacity':self.capacity(excluding=w['id']),'minimum_memory_gib':m.get('requirements',{}).get('memory_gib',w['memory_gib']),'restart_policy':(engine or {}).get('HostConfig',{}).get('RestartPolicy',{}).get('Name','unless-stopped')}
   if action=='database_connection':return managed_database.credentials(self,w)
   if action=='dm_password':return {'password':w['config']['dm_password']}
   if action=='database':return self.configure_database(w,data)
   raise Fault('Unknown local operation.',404)

class Handler(http.server.BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_GET(self):
  try:
   if self.path.startswith('/transfer-download/'):
    parts=self.path.split('/');require(len(parts)==4,'Invalid download.',404)
    with self.server.agent.lock:
     self.server.agent.authorize_stream('transfer_download',{},self.headers.get('X-Local-Session',''));path=transfers.download(self.server.agent,{'transfer':parts[2],'filename':parts[3]});stream=path.open('rb')
    self.send_response(200);self.send_header('Content-Type','application/zip');self.send_header('Content-Length',str(path.stat().st_size));self.end_headers()
    try:
     with stream:
      for block in iter(lambda:stream.read(1024**2),b''):self.wfile.write(block)
    except (BrokenPipeError,ConnectionResetError):pass
    return
   require(self.path.startswith('/player-files/'),'Unknown download.',404);key=self.path[len('/player-files/'):]
   with self.server.agent.lock:
    self.server.agent.authorize_stream('player_download',{'id':key},self.headers.get('X-Local-Session',''));files=local_modules.player_files(self.server.agent,key)
  except Fault as error:
   raw=json.dumps({'error':str(error)}).encode();self.send_response(error.status);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw);return
  self.send_response(200);self.send_header('Content-Type','application/zip');self.end_headers()
  try:
   for block in local_modules.player_zip(self.server.agent,files):self.wfile.write(block)
  except (BrokenPipeError,ConnectionResetError):pass
 def do_POST(self):
  try:
   length=int(self.headers.get('Content-Length','0'))
   if self.path=='/maintenance':
    # Local host root only. Never exposed by the browser proxy.
    require(self.connection.family==socket.AF_UNIX and struct.unpack('3i',self.connection.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]==0,'Host administrator required.',403)
    require(0<length<=1024,'Invalid maintenance request.');data=json.loads(self.rfile.read(length))
    with self.server.agent.lock:
     update_jobs.guard(self.server.agent,'removal')
     if data.get('action')=='export_all':
      lease=data.get('lease');require(isinstance(lease,str) and re.fullmatch('[a-f0-9]{32}',lease),'Invalid maintenance lease.')
      require(not getattr(self.server.agent,'maintenance_mode',False),'Another removal session is active. Finish it or restart the management worker.',409)
      value=transfers.export_start(self.server.agent,{'confirm':True});self.server.agent.maintenance_mode=True;self.server.agent.maintenance_owner=lease;self.server.agent.transfer_active=True
     elif data.get('action')=='status':value=transfers.record(self.server.agent,data.get('id'))
     elif data.get('action')=='cancel':
      require(data.get('lease')==getattr(self.server.agent,'maintenance_owner',None) and data.get('lease'),'This removal session does not own the maintenance lease.',409)
      self.server.agent.maintenance_mode=False;self.server.agent.maintenance_owner=None;self.server.agent.transfer_active=self.server.agent.busy;value={'ok':True}
     else:raise Fault('Unknown maintenance operation.',404)
   elif self.path.startswith('/transfer-upload/'):
    key=self.path[len('/transfer-upload/'):];require(0<length<=4*1024**2,'Invalid upload size.');raw=self.rfile.read(length);require(len(raw)==length,'Incomplete upload.')
    with self.server.agent.lock:
     self.server.agent.authorize_stream('transfer_upload',{},self.headers.get('X-Local-Session',''));value=transfers.upload(self.server.agent,key,int(self.headers.get('X-Upload-Offset','-1')),raw)
   elif self.path.startswith('/upload/'):
    parts=self.path.split('/');require(len(parts)==4 and 0<length<=local_modules.CHUNK,'Invalid upload request.');offset=int(self.headers.get('X-Upload-Offset','-1'));raw=self.rfile.read(length);require(len(raw)==length,'Incomplete upload chunk.')
    with self.server.agent.lock:
     self.server.agent.authorize_stream('local_upload',{'id':parts[2]},self.headers.get('X-Local-Session',''));value=local_modules.upload(self.server.agent,parts[2],parts[3],offset,raw)
   else:
    require(self.path=='/' and 0<length<=1024**2,'Invalid request length.');req=json.loads(self.rfile.read(length));require(isinstance(req,dict) and set(req)<={'action','data','session'} and {'action','data'}<=set(req) and isinstance(req['data'],dict) and (length<=65536 or req['action'] in ('local_finalize','local_draft','local_preview')),'Invalid request.');value=self.server.agent.authorized(req['action'],req['data'],req.get('session',''))
   status=200
  except Fault as e:value={'error':str(e)};status=e.status
  except Exception:value={'error':'The local operation could not finish. Review the current job and try again.'};status=500
  raw=json.dumps(value).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
class Server(socketserver.ThreadingMixIn,socketserver.UnixStreamServer):daemon_threads=True

def main():
 os.umask(0o077);agent=Agent();path=Path(os.environ.get('WORLDKEEPER_SOCKET','/run/worldkeeper/agent.sock'));path.parent.mkdir(parents=True,exist_ok=True);path.unlink(missing_ok=True)
 with Server(str(path),Handler) as server:server.agent=agent;path.chmod(0o600);server.serve_forever()
if __name__=='__main__':main()

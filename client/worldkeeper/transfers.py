"""Authenticated asynchronous export/import, shared by the host uninstaller."""
import contextvars,copy,hashlib,json,os,re,secrets,shutil,threading,time
from pathlib import Path
from .common import Fault,require,safe,ident,read_json,atomic_json,json_paths,checksum,purge_json,remove_json
from . import world_archive as archive,settings,managed_database,local_modules,nwsync
from .downloads import ROOTS

def key(value):
 require(isinstance(value,str) and re.fullmatch('[a-f0-9]{32}',value),'Invalid transfer identifier.');return value
def folder(agent,value):return safe(agent.root,'transfers/'+key(value))
def record(agent,value):
 row=read_json(agent.root/'transfers'/(key(value)+'.json'));require(row,'Transfer not found.',404);return row
def save(agent,row,**changes):
 row.update(changes,updated_at=time.time());atomic_json(agent.root/'transfers'/(row['id']+'.json'),row)
def listing(agent):
 rows=[read_json(p) for p in json_paths(agent.root/'transfers','*.json')]
 return {'entries':sorted(rows,key=lambda r:r['created_at'],reverse=True)[:100],'busy':agent.busy,'scope':'Private world ZIPs include game passwords and player data. Store them securely. Imports remain archived until resource allocation is reviewed.'}
def create(agent,kind):
 require(not agent.busy,'Wait for the current operation to finish.',409)
 row={'id':secrets.token_hex(16),'kind':kind,'state':'new','created_at':time.time(),'message':'Waiting'}
 folder(agent,row['id']).mkdir(parents=True,mode=0o700);save(agent,row);return row
def start(agent,row,fn):
 require(not agent.busy,'Wait for the current operation to finish.',409);agent.busy=True;agent.transfer_active=True
 save(agent,row,state='running',message='Preparing '+row['kind'])
 def worker():
  try:fn(agent,row)
  except Exception as error:
   save(agent,row,state='failed',message=str(error) if isinstance(error,Fault) else 'Transfer failed; originals are retained. Check free space and retry.')
   agent.audit(None,'World transfer failed',row['id']+' · '+row['kind']+' · '+type(error).__name__)
  finally:agent.transfer_active=bool(getattr(agent,'maintenance_mode',False));agent.busy=False
 threading.Thread(target=contextvars.copy_context().run,args=(worker,),daemon=True).start();return {'id':row['id']}

def export_start(agent,data):
 require(data.get('confirm') is True,'Confirm exporting private world data.')
 worlds=[agent.world(data['id'])] if data.get('id') else [read_json(p) for p in json_paths(agent.root/'worlds','*.json')]
 for w in worlds:settings.stopped(agent,w)
 require(not agent.busy,'Wait for the current job to finish.',409)
 row=create(agent,'export');row['worlds']=[w['id'] for w in worlds]
 return start(agent,row,export_job)

def export_one(agent,w,destination,progress=lambda _:None):
 settings.stopped(agent,w);root=safe(agent.root,'instances/'+ident(w['id']));require(root.is_dir(),'World files are missing.',409)
 stage=destination.parent/('.database-'+w['id']);tables=[]
 try:
  if w['database']=='mariadb':
   require(w.get('database_provider')=='managed','External database worlds need an external database backup before portable export. Nothing will be removed.',409)
   c=read_json(root/'database.json');require(c and c.get('provider')=='managed','World database configuration is incomplete.',409)
   require((c['database'],c['username'])==managed_database.identity(w),'World database identity mismatch.',409)
   progress('Exporting private database for '+w['name'])
   with managed_database.connect(agent,c['username'],c['password'],c['database']) as connection:tables=archive.export_database(connection,stage)
  result=read_json(root/'manifest.json');require(result,'World manifest is missing.',409)
  records={}
  if getattr(agent,'store',None):
   records={path:json.loads(raw) for path,raw in agent.store.execute('SELECT path,payload FROM documents WHERE path LIKE %s',(f'instances/{w["id"]}/%',),True)}
  payload=[('instance/'+name,p) for name,p in archive.files(root)]
  caches={}
  for f in result['manifest'].get('requirements',{}).get('client_files',[]):
   path=local_modules.cache_path(agent,f['sha256']);require(path.is_file() and archive.digest(path)==f['sha256'],'A player dependency is missing from the local cache. Restore it before exporting.',409);caches[f['sha256']]=path
  for sha,path in caches.items():payload.append(('cache/'+sha,path))
  if stage.exists():payload.extend(('database/'+name,p) for name,p in archive.files(stage))
  native=settings.native_values(settings.parse(settings.read_file(agent,w)[1]),w)
  metadata={'created_at':time.time(),'world':w,'manifest':result,'records':records,'native':native,'database_tables':tables,
   'notes':['Private backup: contains player data and game credentials.','Original instance files are preserved; imported network settings and allocation are regenerated.','Historical snapshots and settings records are preserved as references; local users and sessions are not transferred.']}
  progress('Writing and verifying '+w['name']);return archive.write_archive(destination,metadata,payload)
 finally:
  if stage.exists():shutil.rmtree(stage)

def export_job(agent,row):
 completed=[]
 for world in row['worlds']:
  w=agent.world(world);path=folder(agent,row['id'])/(world+'.zip')
  details=export_one(agent,w,path,lambda message:save(agent,row,message=message))
  completed.append({'world':world,'name':w['name'],'filename':path.name,**details});save(agent,row,exports=completed)
 save(agent,row,state='complete',message=f'{len(completed)} world exports verified.',exports=completed)
 agent.audit(None,'Worlds exported',row['id']+' · '+str(len(completed))+' private archives verified.')

def download(agent,data):
 row=record(agent,data.get('transfer'));require(row['kind']=='export' and row['state']=='complete','Export is not ready.',409)
 name=data.get('filename');item=next((v for v in row['exports'] if v['filename']==name),None);require(item,'Archive not found.',404)
 path=safe(folder(agent,row['id']),name);require(path.is_file() and path.stat().st_size==item['bytes'],'Archive is unavailable.',404);return path

def begin_import(agent,data):
 length=data.get('bytes');require(type(length) is int and 0<length<=archive.MAX_BYTES+archive.MAX_METADATA,'Choose a world ZIP of at most 64 GiB.')
 require(shutil.disk_usage(agent.root).free>length*3+512*1024**2,'Insufficient room for upload, extraction and restoration.',409)
 row=create(agent,'import');save(agent,row,state='uploading',bytes=length,uploaded=0,message='Upload the world export ZIP.');return {'id':row['id']}
def upload(agent,value,offset,raw):
 row=record(agent,value);require(row['kind']=='import' and row['state']=='uploading','This upload is closed.',409)
 require(offset==row['uploaded'] and 0<len(raw)<=4*1024**2 and offset+len(raw)<=row['bytes'],'Upload offset or size does not match.',409)
 path=folder(agent,value)/'upload.zip'
 with path.open('xb' if offset==0 else 'ab') as out:os.chmod(path,0o600);out.write(raw)
 save(agent,row,uploaded=offset+len(raw));return {'uploaded':row['uploaded']}

def review(agent,data):
 row=record(agent,data.get('id'));require(row['state']=='uploading' and row['uploaded']==row['bytes'],'Finish the ZIP upload first.',409)
 return start(agent,row,review_job)
def review_job(agent,row):
 stage=folder(agent,row['id'])/'staged';stage.mkdir(mode=0o700)
 descriptor=archive.inspect_archive(folder(agent,row['id'])/'upload.zip',stage)
 validate_descriptor(agent,descriptor,stage)
 atomic_json(folder(agent,row['id'])/'descriptor.json',descriptor)
 save(agent,row,state='review',name=descriptor['world']['name'],message='Checksums verified. Import as a new archived server, then review its allocation before starting.',database=descriptor['world']['database'],files=len(descriptor['files']))

def validate_descriptor(agent,d,stage):
 from .agent import validate_plugins
 from . import plugins as nwnx_plugins
 w=d.get('world');require(isinstance(w,dict) and isinstance(w.get('config'),dict),'Missing world settings.')
 ident(w.get('id'));require(isinstance(w.get('name'),str) and 1<=len(w['name'])<=64,'Invalid world name.')
 require(w.get('database') in ('native','sqlite','mariadb','none'),'Unsupported persistence type.')
 plugins=w.get('plugins',[]);validate_plugins(plugins);nwnx_plugins.validate(w)
 require(not w.get('runtime_profile') or w['runtime_profile'] in agent.profiles,'This export needs a runtime not included in this client.')
 config=w['config'];module=config.get('module');require(isinstance(module,str) and re.fullmatch(r'[^/\\\x00-\x1f]{1,128}\.mod',module,re.I),'Invalid starting module.')
 require(safe(stage,'instance/home/modules/'+module).is_file(),'The starting module is missing.')
 for name,(_,_,kind,_,bounds) in settings.CORE.items():
  v=config.get(name)
  require((kind=='boolean' and type(v) is bool) or (kind=='integer' and type(v) is int and bounds[0]<=v<=bounds[1]) or (kind=='string' and isinstance(v,str) and 1<=len(v)<=64 and all(ord(c)>=32 for c in v)),'Invalid gameplay setting: '+name)
 require(config['min_level']<=config['max_level'],'Invalid level range.')
 for name in ('player_password','dm_password'):
  v=config.get(name,'');require(isinstance(v,str) and len(v)<=64 and v.isascii() and all(32<=ord(c)<127 for c in v),'Invalid game password.')
 require(type(config.get('nwnx_enabled',True)) is bool,'Invalid runtime setting.')
 require(isinstance(d.get('native'),dict) and set(d['native'])<=set(settings.NATIVE),'Invalid native settings.')
 for k,v in d['native'].items():settings.validate_value(settings.NATIVE[k],v)
 tables=d.get('database_tables',[]);archive.validate_tables(tables)
 require(w['database']=='mariadb' or not tables,'Unexpected database payload.')
 for table in tables:require(safe(stage,'database/'+table['name']+'.jsonl').is_file(),'Missing database table data.')
 for item in d['files']:
  path=item['path']
  if path.startswith('cache/'):require(re.fullmatch('cache/[a-f0-9]{64}',path) and path[6:]==item['sha256'],'Invalid cached dependency.')
  if path.startswith('instance/home/'):
   rel=path[len('instance/home/'):]
   # Unsupported top-level files remain reference data; only game-data roots are activated.
   if rel.split('/')[0] in ROOTS|{'servervault','saves','nwsync','logs'}:
    require(not rel.lower().endswith(('.so','.dll','.exe','.sh','.bat','.cmd','.com')),'Executable host components cannot be imported.')
 result=d.get('manifest',{});require(isinstance(result.get('manifest'),dict),'Missing original manifest.')
 require(result.get('sha256')==checksum(result['manifest']),'Original manifest checksum mismatch.')
 clients=result['manifest'].get('requirements',{}).get('client_files',[]);require(isinstance(clients,list) and len(clients)<=20000,'Invalid player file inventory.')
 for f in clients:
  require(isinstance(f,dict) and isinstance(f.get('sha256'),str) and re.fullmatch('[a-f0-9]{64}',f['sha256']),'Invalid player file record.')
  path=f.get('path');safe(Path('/worldkeeper-player-check'),path);require(path.split('/')[0] in local_modules.CLIENT_ROOTS,'Unexpected player file location.')
  require(safe(stage,'cache/'+f['sha256']).is_file(),'Missing player dependency.')
  require(archive.digest(safe(stage,'cache/'+f['sha256']))==f['sha256'] and type(f.get('bytes')) is int and safe(stage,'cache/'+f['sha256']).stat().st_size==f['bytes'],'Invalid player dependency checksum.')
 return w

def import_start(agent,data):
 require(data.get('confirm') is True,'Confirm restoring this private world export.')
 row=record(agent,data.get('id'));require(row['kind']=='import' and row['state']=='review','Review the archive first.',409)
 name=data.get('name') or row['name'];require(isinstance(name,str) and 1<=len(name)<=64 and all(ord(c)>=32 for c in name),'Use a server name of 1–64 characters.')
 row['name']=name;return start(agent,row,import_job)

def import_job(agent,row):
 import tomlkit
 stage=folder(agent,row['id'])/'staged';d=read_json(folder(agent,row['id'])/'descriptor.json');old=validate_descriptor(agent,d,stage)
 wid='imported-'+secrets.token_hex(6);root=safe(agent.root,'instances/'+wid);root.mkdir(parents=True,mode=0o700)
 w=None
 try:
  # Retain everything in the original archive, activate only bounded game data.
  home=root/'home';home.mkdir()
  for rel,path in archive.files(stage/'instance/home'):
   if rel.split('/')[0] in ROOTS|{'servervault','saves','nwsync','logs'}:
    target=safe(home,rel);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target);target.chmod(0o600)
  config={k:old['config'][k] for k in settings.CORE};config.update(module=old['config']['module'],server_name=row['name'],public_server=False,player_password=old['config'].get('player_password',''),dm_password=old['config'].get('dm_password') or secrets.token_urlsafe(18),admin_password=secrets.token_urlsafe(24),nwnx_enabled=old['config'].get('nwnx_enabled',True))
  edition='local:'+secrets.token_hex(16)
  w={'id':wid,'name':row['name'],'edition':edition,'port':5121,'cpus':[],'memory_gib':2,'phase':'archived','config':config,'baseline':copy.deepcopy(config),'native_options':d['native'],'native_baseline':d['native'],'plugins':old['plugins'],'runtime_profile':old.get('runtime_profile'),'database':old['database'],'imported_at':time.time(),'source_world':old['id'],'source_transfer':row['id']}
  for key in ('plugin_overrides','dotnet_assembly','dotnet_new_bootstrap'):
   if key in old:w[key]=copy.deepcopy(old[key])
  doc=tomlkit.document();raw=settings.build_document(w,doc,d['native']);settings.write_raw(home/'settings.tml',raw)
  original=copy.deepcopy(d['manifest']['manifest']);clients=original.get('requirements',{}).get('client_files',[])
  for f in clients:
   target=local_modules.cache_path(agent,f['sha256']);target.parent.mkdir(parents=True,exist_ok=True);source=stage/'cache'/f['sha256']
   if not target.exists():shutil.copyfile(source,target);target.chmod(0o600)
   require(archive.digest(target)==f['sha256'],'Cached dependency conflict.')
  inventory=[]
  for rel,path in archive.files(home):
   if rel.split('/')[0] in ROOTS or rel=='settings.tml':
    md5=hashlib.md5(usedforsecurity=False)
    with path.open('rb') as stream:
     for block in iter(lambda:stream.read(archive.CHUNK),b''):md5.update(block)
    f={'path':rel,'sha256':archive.digest(path),'md5':md5.hexdigest(),'bytes':path.stat().st_size};inventory.append(f)
    if not clients and rel.split('/')[0] in local_modules.CLIENT_ROOTS:
     cache=local_modules.cache_path(agent,f['sha256']);cache.parent.mkdir(parents=True,exist_ok=True)
     if not cache.exists():shutil.copyfile(path,cache);cache.chmod(0o600)
     require(archive.digest(cache)==f['sha256'],'An existing player-file cache object is damaged. Repair the local cache before importing.',409)
  if not clients:clients=[f for f in inventory if f['path'].split('/')[0] in local_modules.CLIENT_ROOTS]
  minimum=original.get('requirements',{}).get('memory_gib',2);require(type(minimum) is int and 1<=minimum<=128,'Invalid memory requirement.');w['memory_gib']=minimum
  manifest={'schema':'worldkeeper.manifest/v1','entity_id':edition,'audience':'server','files':inventory,'bytes':sum(f['bytes'] for f in inventory),'blockers':[],'requirements':{'config':config,'memory_gib':minimum,'database':w['database'],'plugins':w['plugins'],'runtime_profile':w['runtime_profile'],'client_files':clients,'installation_notes':['Imported private world; allocation must be reviewed before Start.']}}
  atomic_json(root/'manifest.json',{'manifest':manifest,'sha256':checksum(manifest)})
  if w['database']=='mariadb':
   save(agent,row,message='Restoring the world into a new private database.');managed_database.prepare(agent,w,initialize=False)
   c=read_json(root/'database.json')
   with managed_database.connect(agent,c['username'],c['password'],c['database']) as connection:archive.import_database(connection,stage/'database',d['database_tables'])
  w['phase']='archived';w['nwsync']={'enabled':False};agent.write(w)
  # The source ZIP and extracted history remain private until explicitly removed.
  save(agent,row,state='complete',world=wid,message='World imported and archived. Restore it to review CPU/RAM/port allocation, then Start when ready.')
  agent.audit(w,'World imported','Verified archive restored to a separate archived instance; public listing and NWSync disabled.')
 except Exception:
  if w and w.get('database_provider')=='managed':managed_database.remove(agent,w)
  purge_json(root);remove_json(agent.root/'worlds'/(wid+'.json'));shutil.rmtree(root)
  raise

def remove(agent,data):
 row=record(agent,data.get('id'));require(data.get('confirm') is True and row['state']!='running' and not agent.busy,'Confirm removing an idle transfer.',409)
 path=folder(agent,row['id']);shutil.rmtree(path);remove_json(agent.root/'transfers'/(row['id']+'.json'));return {'ok':True,'message':'Transfer files removed; provisioned worlds are unchanged.'}

def dispatch(agent,action,data):
 if action=='transfer_list':return listing(agent)
 if action=='transfer_status':return record(agent,data.get('id'))
 if action=='transfer_export':return export_start(agent,data)
 if action=='transfer_begin':return begin_import(agent,data)
 if action=='transfer_review':return review(agent,data)
 if action=='transfer_import':return import_start(agent,data)
 if action=='transfer_remove':return remove(agent,data)
 raise Fault('Unknown transfer action.',404)

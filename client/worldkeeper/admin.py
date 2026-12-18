"""Bounded player controls, progress snapshots and local resource allocation."""
import base64,copy,hashlib,json,os,re,secrets,shutil,time
from .common import json_paths,remove_json,json_exists,json_mtime,purge_json,Fault,require,read_json,atomic_json,safe,checksum
from . import settings

PROGRESS=('servervault','database','saves')
MAX_BYTES=2*1024**3

def players(agent,w):
 e=agent.engine(w)
 if not e or not e['State']['Running']:return {'players':[],'available':False,'message':'Server is stopped.'}
 if not w['config'].get('nwnx_enabled',True):return {'players':[],'available':False,'message':'Live player controls need this edition’s NWNX bridge.'}
 result=agent.docker.bridge(agent.name(w),'status');rows=[]
 for p in result['players']:
  rows.append({k:p[k] for k in ('id','name','player','dm')}|{'token':hashlib.sha256((p['id']+'|'+p['key']).encode()).hexdigest()})
 return {'players':rows,'available':True,'module':result.get('module','')}

def player_action(agent,w,action,data):
 e=agent.engine(w);require(e and e['State']['Running'] and w['config'].get('nwnx_enabled',True),'Live controls need a running server with its NWNX bridge.',409)
 if action=='broadcast':
  message=data.get('message');require(isinstance(message,str) and 1<=len(message)<=512 and message.isascii() and all(32<=ord(c)<127 for c in message),'Use a one-line message with 1–512 printable characters.')
  agent.docker.bridge(agent.name(w),'broadcast',message);agent.audit(w,'Broadcast sent',message)
 elif action=='save_players':agent.docker.bridge(agent.name(w),'save');agent.audit(w,'Characters saved','Requested an export of connected characters.')
 elif action=='kick':
  require(data.get('confirm') is True,'Confirm disconnecting this player.')
  current=agent.docker.bridge(agent.name(w),'status')['players']
  p=next((p for p in current if p['id']==data.get('player') and hashlib.sha256((p['id']+'|'+p['key']).encode()).hexdigest()==data.get('token')),None)
  require(p,'That player connection has changed. Refresh the player list.',409)
  agent.docker.bridge(agent.name(w),'kick',p['id'],p['key']);agent.audit(w,'Player disconnected',p['name'])
 return {'ok':True}

def credentials(agent,w,data):
 settings.stopped(agent,w);require(data.get('confirm') is True,'Confirm the access change.')
 require(set(data)<={'id','player_password','clear_player_password','dm_password','generate_dm','confirm'},'Unknown access option.')
 c=dict(w['config'])
 for field in ('player_password','dm_password'):
  if field in data:
   value=data[field];require(isinstance(value,str) and 1<=len(value)<=64 and value.isascii() and all(32<=ord(ch)<127 for ch in value),'Use a password of 1–64 printable characters.');c[field]=value
 require(not (data.get('clear_player_password') and 'player_password' in data),'Choose a password or clear it, not both.')
 require(not (data.get('generate_dm') and 'dm_password' in data),'Choose a DM password or generate it, not both.')
 if data.get('clear_player_password') is True:c['player_password']=''
 if data.get('generate_dm') is True:c['dm_password']=secrets.token_urlsafe(18)
 require(c!=w['config'],'Choose an access change.');w['config']=c;agent.write(w);agent.audit(w,'Access updated','Game access credentials changed; local console access is unchanged.')
 return {'ok':True,'message':'Game access updated for the next start.'}

def allocation(agent,w,data):
 settings.stopped(agent,w);require(w['phase']=='ready','Restore an archived server to allocate its resources.',409)
 require(data.get('confirm') is True and data.get('revision')==checksum(w),'Refresh and confirm the resource allocation.',409)
 cap=agent.capacity(excluding=w['id']);manifest=read_json(safe(agent.root,'instances/'+w['id']+'/manifest.json'))['manifest']
 memory=data.get('memory_gib');cpus=data.get('cpus');port=data.get('port')
 require(type(memory) is int and manifest['requirements']['memory_gib']<=memory<=cap['memory_available_gib'],'Choose enough available RAM for this edition.')
 require(cpus in cap['core_slots'],'Choose an available physical core.')
 require(type(port) is int and (port==5121 if agent.config.get('single_game_port') else 1024<=port<=65535 and port not in cap['used_ports']),'This installation uses UDP 5121 for one active world at a time.')
 w.update(memory_gib=memory,cpus=cpus,port=port);agent.write(w);agent.audit(w,'Allocation updated','New allocation applies on next start.')
 return {'ok':True,'message':'Resources saved. Start the server when ready.'}

def backup_root(agent,w):return safe(agent.root,'instances/'+w['id']+'/progress-backups')
def backup_id(value):
 require(isinstance(value,str) and re.fullmatch('[0-9]{16,22}-[a-f0-9]{8}',value),'Invalid backup identifier.');return value

def backup_list(agent,w):
 root=backup_root(agent,w);rows=[]
 if root.exists():
  for path in sorted(root.glob('*/manifest.json'),reverse=True):
   safe(root,str(path.relative_to(root)));record=read_json(path);rows.append({k:record[k] for k in ('id','at','bytes','file_count','label')})
 return {'entries':rows,'scope':'Local characters, native databases, saves and gameplay settings. MariaDB data is not included.','external_database':w['database']=='mariadb','database_provider':w.get('database_provider')}

def collect_progress(agent,w):
 root=settings.home(agent,w);files=[];size=0
 for name in PROGRESS:
  directory=safe(root,name)
  if not directory.exists():continue
  require(directory.is_dir(),'Invalid progress directory.',409)
  for path in directory.rglob('*'):
   require(not path.is_symlink(),'Progress backups cannot include symbolic links.',409)
   if not path.is_file():continue
   rel=str(path.relative_to(root));safe(root,rel);length=path.stat().st_size;size+=length;files.append((rel,path,length))
   require(size<=MAX_BYTES and len(files)<=20000,'This progress set exceeds the built-in snapshot limit. Use a host backup.',409)
 return files,size

def backup_create(agent,w,data):
 settings.stopped(agent,w);require(not agent.busy,'Wait for provisioning to finish.',409)
 label=data.get('label','Manual backup');require(isinstance(label,str) and 1<=len(label)<=100 and all(ord(c)>=32 for c in label),'Use a short backup label.')
 require(len(backup_list(agent,w)['entries'])<50,'Keep at most 50 progress backups; remove an old backup first.',409)
 files,size=collect_progress(agent,w);require(shutil.disk_usage(agent.root).free>size+256*1024**2,'Insufficient space for a progress backup.',409)
 key=str(time.time_ns())+'-'+secrets.token_hex(4);root=backup_root(agent,w);root.mkdir(parents=True,exist_ok=True);pending=safe(root,'.creating-'+key);pending.mkdir(mode=0o700);records=[]
 try:
  for rel,path,length in files:
   target=safe(pending,'files/'+rel);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target);os.chmod(target,0o600)
   with target.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
   records.append({'path':rel,'bytes':length,'sha256':digest})
  _,_,native,error=settings.current(agent,w);require(not error,'Repair the settings file before creating a progress backup.',409)
  record={'id':key,'at':time.time(),'label':label,'bytes':size,'file_count':len(files),'files':records,'config':{k:w['config'][k] for k in settings.CORE},'native':native,'world':w['id'],'edition':w['edition']}
  atomic_json(pending/'manifest.json',record);os.replace(pending,safe(root,key))
 except Exception:shutil.rmtree(pending);raise
 agent.audit(w,'Progress backup created',label);return {'ok':True,'id':key,'message':'Local progress backup created.'}

def recover_progress(agent,key):
 journal=safe(agent.root,'instances/'+key+'/progress-restore.json');record=read_json(journal)
 if not record:return
 w=record['world'];require(w['id']==key and re.fullmatch('[.]restore-[a-f0-9]{16}',record['stage']),'Invalid progress recovery record.',409)
 stage=safe(agent.root,'instances/'+key+'/'+record['stage']);live=settings.home(agent,w)
 if not record.get('committed'):
  for name,existed in reversed(record['moves']):
   require(name in PROGRESS and type(existed) is bool,'Invalid progress recovery directory.',409)
   original=safe(live,name);old=safe(stage,'old/'+name)
   if old.exists():
    if original.exists():shutil.rmtree(original)
    os.replace(old,original)
   elif not existed and original.exists():shutil.rmtree(original)
  # Discard an interrupted settings commit from this restore and recover its old pair.
  remove_json(safe(agent.root,'instances/'+key+'/settings-pending.json'))
  settings.write_raw(safe(live,'settings.tml'),base64.b64decode(record['file'],validate=True));agent.write(w)
 if stage.exists():shutil.rmtree(stage)
 remove_json(journal)

def backup_restore(agent,w,data):
 settings.stopped(agent,w);require(data.get('confirm') is True,'Confirm restoring this progress backup.');key=backup_id(data.get('backup'))
 root=safe(backup_root(agent,w),key);record=read_json(safe(root,'manifest.json'));require(record and record['world']==w['id'] and record['edition']==w['edition'],'Backup does not belong to this edition.',409)
 require(len(record['files'])<=20000 and record['bytes']<=MAX_BYTES,'Invalid backup size.')
 for item in record['files']:
  require(item['path'].split('/')[0] in PROGRESS,'Invalid progress backup file.');path=safe(root,'files/'+item['path'])
  require(path.is_file() and path.stat().st_size==item['bytes'],'A backup file is missing.',409)
  with path.open('rb') as stream:require(hashlib.file_digest(stream,'sha256').hexdigest()==item['sha256'],'A backup file failed verification.',409)
 raw,_,_,_=settings.current(agent,w);changes={'revision':settings.revision(w,raw),'changes':record['config'],'native':record['native'],'confirm':True}
 settings_changed=True
 try:settings.proposal(agent,w,changes)
 except Fault as error:
  if str(error)!='No settings have changed.':raise
  settings_changed=False
 safety=backup_create(agent,w,{'label':'Before restore '+key})['id']
 stage=safe(agent.root,'instances/'+w['id']+'/.restore-'+secrets.token_hex(8));stage.mkdir(mode=0o700);live=settings.home(agent,w)
 journal=safe(agent.root,'instances/'+w['id']+'/progress-restore.json')
 recovery={'stage':stage.name,'world':w,'file':base64.b64encode(raw).decode(),'moves':[],'committed':False}
 try:
  for name in PROGRESS:safe(stage,'new/'+name).mkdir(parents=True)
  for item in record['files']:
   target=safe(stage,'new/'+item['path']);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(safe(root,'files/'+item['path']),target);os.chmod(target,0o600)
  atomic_json(journal,recovery)
  for name in PROGRESS:
   original=safe(live,name);old=safe(stage,'old/'+name);old.parent.mkdir(exist_ok=True)
   existed=original.exists();recovery['moves'].append([name,existed]);atomic_json(journal,recovery)
   if existed:os.replace(original,old)
   os.replace(safe(stage,'new/'+name),original)
  if settings_changed:settings.change(agent,w,changes,apply=True)
  recovery['committed']=True;atomic_json(journal,recovery)
 except Exception:
  if json_exists(journal):recover_progress(agent,w['id'])
  elif stage.exists():shutil.rmtree(stage)
  raise
 recover_progress(agent,w['id'])
 agent.audit(w,'Progress restored','Restored '+key+'; pre-restore backup '+safety+' retained.')
 return {'ok':True,'message':'Local progress restored; server remains stopped. A pre-restore backup was retained.'}

def backup_delete(agent,w,data):
 require(data.get('confirm') is True,'Confirm deleting this backup.');key=backup_id(data.get('backup'));root=safe(backup_root(agent,w),key)
 require(root.is_dir(),'Backup not found.',404);shutil.rmtree(root);agent.audit(w,'Progress backup deleted',key);return {'ok':True}

"""Typed gameplay settings, pinned edition defaults and reversible configuration saves."""
import base64,copy,hashlib,json,math,os,re,secrets,time
from pathlib import Path
import tomlkit
from .common import json_paths,remove_json,json_exists,json_mtime,purge_json,Fault,require,read_json,atomic_json,safe,checksum

CATALOG=json.loads(Path(__file__).with_name('settings_catalog.json').read_text())
NATIVE={r['key']:r for r in CATALOG['settings']}
SLEEP='server.tweaks.power-saving.clients-required-to-disable'
PROTECTED={'server.autosave.enabled':False,'server.autosave.interval':0,'server.reload-when-empty':False,'taskmanager.threadpool.max-size':2}
LAUNCH={'server.one-party-only':'NWN_ONEPARTY','server.allow-player-pausing':'NWN_PAUSEANDPLAY'}
CORE={
 'server_name':('Server name','Identity & access','string','server.identity.name',None),
 'public_server':('Public listing','Identity & access','boolean','server.identity.public',None),
 'max_players':('Maximum players','Players & world behavior','integer','server.login.max-players',(1,96)),
 'pvp':('PvP mode','Players & world behavior','integer','server.pvp-mode',(0,2)),
 'difficulty':('Difficulty','Character rules','integer','ruleset.difficulty',(1,4)),
 'min_level':('Minimum level','Character rules','integer','ruleset.min-character-level',(1,40)),
 'max_level':('Maximum level','Character rules','integer','ruleset.max-character-level',(1,40)),
 'enforce_legal':('Enforce legal characters','Character rules','boolean','ruleset.enforce-legal-characters',None),
 'item_level':('Item level restrictions','Character rules','boolean','ruleset.item-level-restrictions',None),
}
RESET_CORE=set(CORE)-{'server_name','public_server'}

def home(agent,w):return safe(agent.root,'instances/'+w['id']+'/home')
def read_file(agent,w):
 path=safe(home(agent,w),'settings.tml');require(not path.exists() or path.is_file() and path.stat().st_size<=2*1024**2,'The settings file is too large or is not a regular file.',409)
 return path,path.read_bytes() if path.exists() else b''
def parse(raw):
 try:return tomlkit.parse(raw.decode('utf-8'))
 except (ValueError,UnicodeError):raise Fault('settings.tml cannot be parsed. Restore defaults or a saved configuration; the current file is retained in recovery history.',409) from None

def lookup(doc,key,default=None):
 for part in key.split('.'):
  if not isinstance(doc,dict) or part not in doc:return default
  doc=doc[part]
 return doc.unwrap() if hasattr(doc,'unwrap') else doc

def put(doc,key,value):
 parts=key.split('.');node=doc
 for part in parts[:-1]:
  if part not in node:node[part]=tomlkit.table()
  require(isinstance(node[part],dict),'Unsupported section in settings.tml.',409);node=node[part]
 node[parts[-1]]=value

def validate_value(row,value):
 kind=row['type'];bounds=row.get('constraints',{})
 if kind=='boolean':require(type(value) is bool,row['label']+' must be on or off.')
 elif kind in ('integer','number'):
  require(type(value) is int if kind=='integer' else type(value) in (int,float),row['label']+' needs a valid number.')
  require(math.isfinite(value) and bounds.get('min',0)<=value<=bounds.get('max',2147483647),row['label']+' is outside the allowed range.')
 else:require(isinstance(value,str) and len(value)<=256 and all(ord(c)>=32 for c in value),row['label']+' needs valid text.')
 if 'values' in bounds:require(value in bounds['values'],'Choose a supported value for '+row['label']+'.')
 return value

def native_values(doc,w=None):
 out={}
 for key,row in NATIVE.items():
  value=(w or {}).get('native_options',{}).get(key,lookup(doc,key,row['default']))
  if key==SLEEP and 'sleep_threshold' in (w or {}) and key not in (w or {}).get('native_options',{}):value=w['sleep_threshold']
  try:out[key]=validate_value(row,value)
  except Fault:out[key]=row['default']
 return out

def baseline(agent,w):
 if w.get('native_baseline') is not None:return {k:validate_value(NATIVE[k],v) for k,v in w['native_baseline'].items() if k in NATIVE},'Prepared edition'
 manifest=read_json(safe(agent.root,'instances/'+w['id']+'/manifest.json'),{}).get('manifest',{})
 source=next((f for f in manifest.get('files',[]) if f['path']=='settings.tml'),None)
 doc={};origin='Hosting defaults'
 if source:
  sha=source['sha256'];require(re.fullmatch('[a-f0-9]{64}',sha),'Invalid settings baseline.')
  path=safe(agent.root,'cache/'+sha[:2]+'/'+sha)
  if path.is_file() and path.stat().st_size<=2*1024**2:
   raw=path.read_bytes();require(hashlib.sha256(raw).hexdigest()==sha,'The cached settings baseline failed verification.',409);doc=parse(raw);origin='Prepared edition'
 values=native_values(doc);values[SLEEP]=255
 return values,origin

def revision(w,raw):return checksum({'file':hashlib.sha256(raw).hexdigest(),'config':w['config'],'options':w.get('native_options',{}),'sleep':w.get('sleep_threshold'),'revision':w.get('settings_revision',0)})
def current(agent,w):
 _,raw=read_file(agent,w)
 try:doc=parse(raw);error=None
 except Fault as e:doc={};error=str(e)
 values=native_values(doc,w);return raw,doc,values,error

def listing(agent,w):
 raw,doc,native,error=current(agent,w);defaults,source=baseline(agent,w);rows=[];core_base=w.get('baseline',{})
 for key,(label,group,kind,tml,bounds) in CORE.items():
  constraints={'min':bounds[0],'max':bounds[1]} if bounds else {}
  if key=='pvp':constraints['values']=[0,1,2]
  if key=='difficulty':constraints['values']=[1,2,3,4]
  rows.append({'key':key,'tml_key':tml,'label':label,'group':group,'type':kind,'constraints':constraints,'value':w['config'][key],'default':core_base.get(key,w['config'][key]),'description':'Applied on the next start.','scope':'core'})
 for key,row in NATIVE.items():rows.append(row|{'tml_key':key,'value':native[key],'default':defaults.get(key,row['default']),'scope':'native'})
 return {'revision':revision(w,raw),'settings':rows,'engine':CATALOG['engine'],'baseline_source':source,'protected':CATALOG['protected'],'file_error':error,'running':bool((agent.engine(w) or {}).get('State',{}).get('Running'))}

def stopped(agent,w):
 engine=agent.engine(w);require(not engine or not engine['State']['Running'],'Stop the server before changing its configuration.',409)
 require(w['phase'] in ('ready','archived'),'Finish provisioning before changing settings.',409)

def build_document(w,doc,values):
 for key,value in values.items():put(doc,key,validate_value(NATIVE[key],value))
 for key,(_,_,_,tml,_) in CORE.items():put(doc,tml,w['config'][key])
 for key,value in PROTECTED.items():put(doc,key,value)
 return tomlkit.dumps(doc).encode()

def write_raw(path,raw):
 tmp=safe(path.parent,'.settings-'+secrets.token_hex(12))
 try:
  with tmp.open('xb') as f:os.chmod(tmp,0o600);f.write(raw);f.flush();os.fsync(f.fileno())
  os.replace(tmp,path)
 finally:tmp.unlink(missing_ok=True)

def recover(agent,key):
 path=safe(agent.root,'instances/'+key+'/settings-pending.json');record=read_json(path)
 if not record:return
 w=record['world'];require(w['id']==key,'Invalid settings recovery record.',409)
 raw=base64.b64decode(record['file'],validate=True);require(len(raw)<=2*1024**2,'Invalid settings recovery file.')
 parse(raw);target=safe(home(agent,w),'settings.tml');write_raw(target,raw);agent.write(w);remove_json(path)

def commit(agent,w,candidate,raw_before,raw_after,labels):
 root=safe(agent.root,'instances/'+w['id']);key=str(time.time_ns())+'-'+secrets.token_hex(4)
 _,doc,native,_=current(agent,w)
 snapshot={'id':key,'at':time.time(),'changes':labels,'config':{k:w['config'][k] for k in CORE},'native':native,'file':base64.b64encode(raw_before).decode()}
 atomic_json(safe(root,'settings-history/'+key+'.json'),snapshot)
 candidate['settings_revision']=w.get('settings_revision',0)+1
 pending=safe(root,'settings-pending.json');atomic_json(pending,{'world':candidate,'file':base64.b64encode(raw_after).decode()})
 recover(agent,w['id'])
 histories=sorted(json_paths(safe(root,'settings-history'),'*.json'))
 for path in histories[:-30]:require(not path.is_symlink(),'Unsafe settings history.');remove_json(path)
 if hasattr(agent,'audit'):agent.audit(w,'Settings saved',', '.join(labels))
 return {'ok':True,'message':'Settings saved. They take effect on the next Start.','revision':revision(candidate,raw_after)}

def proposal(agent,w,data):
 stopped(agent,w);raw,doc,values,error=current(agent,w)
 require(data.get('revision')==revision(w,raw),'Settings changed. Refresh before reviewing again.',409)
 require(not error or data.get('reset') is True or data.get('snapshot'),'Restore defaults or a saved configuration to repair settings.tml.',409)
 candidate=copy.deepcopy(w);defaults,_=baseline(agent,w);candidate.setdefault('native_baseline',defaults);core=data.get('changes',{});native=data.get('native',{});labels=[]
 require(isinstance(core,dict) and set(core)<=set(CORE) and isinstance(native,dict) and set(native)<=set(NATIVE),'Unknown or protected setting.')
 if data.get('reset'):
  core={k:w.get('baseline',{}).get(k,w['config'][k]) for k in RESET_CORE};native=defaults
 if data.get('snapshot'):
  key=data['snapshot'];require(isinstance(key,str) and re.fullmatch('[0-9]{16,22}-[a-f0-9]{8}',key),'Invalid saved configuration.')
  snapshot=read_json(safe(agent.root,'instances/'+w['id']+'/settings-history/'+key+'.json'));require(snapshot,'Saved configuration not found.',404)
  core=snapshot['config'];native=snapshot['native']
 for key,value in core.items():
  label,group,kind,tml,bounds=CORE[key];validate_value({'label':label,'type':kind,'constraints':{'min':bounds[0],'max':bounds[1]} if bounds else {}},value)
  if key=='server_name':require(1<=len(value)<=64 and value.isascii(),'Use a server name with 1–64 printable characters.')
  if value!=w['config'][key]:labels.append({'key':key,'label':label,'before':w['config'][key],'after':value})
  candidate['config'][key]=value
 require(candidate['config']['min_level']<=candidate['config']['max_level'],'Minimum level cannot exceed maximum level.')
 for key,value in native.items():
  validate_value(NATIVE[key],value)
  if values[key]!=value:labels.append({'key':key,'label':NATIVE[key]['label'],'before':values[key],'after':value})
  values[key]=value
 candidate['native_options']=values;candidate.pop('sleep_threshold',None);candidate['name']=candidate['config']['server_name']
 if error:labels.append({'key':'file','label':'Repair settings.tml','before':'Invalid file (retained in recovery history)','after':'Valid configuration'})
 after=build_document(candidate,doc,values)
 require(labels or after!=raw,'No settings have changed.')
 return candidate,raw,after,labels

def change(agent,w,data,apply=False):
 candidate,before,after,labels=proposal(agent,w,data)
 if not apply:return {'changes':labels,'message':'Save these settings for the next start. The server stays stopped.'}
 require(data.get('confirm') is True,'Confirm the reviewed settings changes.')
 return commit(agent,w,candidate,before,after,[r['label'] for r in labels])

def prepare(agent,w):
 path,raw=read_file(agent,w);doc=parse(raw);values=native_values(doc,w)
 # The first preparation captures the edition's pristine default values.
 if 'native_baseline' not in w:
  manifest=safe(agent.root,'instances/'+w['id']+'/manifest.json')
  w['native_baseline']=baseline(agent,w)[0] if json_exists(manifest) else native_values(doc);w['native_baseline'][SLEEP]=255;agent.write(w)
 if 'native_options' not in w and 'sleep_threshold' not in w:values[SLEEP]=255
 after=build_document(w,doc,values)
 if after!=raw:write_raw(path,after)
 return values

def history(agent,w):
 directory=safe(agent.root,'instances/'+w['id']+'/settings-history');rows=[]
 if directory.exists() or json_paths(directory,'*.json'):
  for path in sorted(json_paths(directory,'*.json'),reverse=True)[:30]:
   record=read_json(path);rows.append({k:record[k] for k in ('id','at','changes')})
 return {'entries':rows}

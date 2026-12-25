"""Local favorites, archived instances and the shared download cache."""
import hashlib,json,re,secrets,shutil,time
from urllib.parse import urlencode
from .common import json_paths,remove_json,json_exists,json_mtime,purge_json,Fault,require,read_json,atomic_json,safe,checksum

def catalogs(agent):
 value=read_json(agent.root/'catalog-settings.json',{})
 return {k:value.get(k,True) is True for k in ('adventures','worlds')}

def save_catalogs(agent,data):
 require(set(data)=={'adventures','worlds'} and all(type(v) is bool for v in data.values()),'Choose which public directories to enable.')
 require(not agent.busy,'Wait for the current preparation or download to finish.',409)
 atomic_json(agent.root/'catalog-settings.json',data)
 # A previously approved catalog plan must not bypass a newly disabled directory.
 for path in json_paths(agent.root/'plans','*.json'):
  if read_json(path,{}).get('edition','').startswith('edition:'):remove_json(path)
 agent.audit(None,'Public directories changed',', '.join(k+': '+('enabled' if v else 'disabled') for k,v in data.items()))
 return data


def provisioning_defaults(agent,data):
 """Resolve display metadata without downloading files or reserving resources."""
 key=data.get('edition');require(isinstance(key,str) and re.fullmatch('(edition:[a-z0-9][a-z0-9-]{1,95}|local:[a-f0-9]{32})',key),'Choose a catalog edition or reviewed local module.')
 if key.startswith('local:'):
  from . import local_modules
  row=local_modules.read(agent,key.split(':',1)[1]);require(row['state']=='ready','Review the local module before provisioning.',409)
  req=row['manifest']['manifest']['requirements']
 else:
  row=agent.repo.request('/v1/entry?'+urlencode({'id':key}));require(row.get('id')==key and row.get('type')=='edition','The repository returned a different edition.',502)
  download=next((d for d in row.get('downloads',[]) if d.get('audience')=='server' and d.get('ready')),None)
  require(download,'This edition is unavailable for provisioning.',409);req=download['requirements']
 title=row.get('title');require(isinstance(title,str) and title.strip(),'This module has no catalog title.',502)
 title=' '.join(''.join(c for c in title if ord(c)>=32 and ord(c)!=127).split())[:300]
 require(title,'This module has no usable title.',502)
 memory=req.get('memory_gib',4);require(type(memory) is int and 1<=memory<=1024,'Invalid module memory requirement.',502)
 return {'edition':key,'title':title,'name':title[:64].strip(),'memory_gib':max(2,memory),'module':req.get('config',{}).get('module','')}


def favorite_path(agent):
 from .access import ACTOR
 actor=ACTOR.get()
 return agent.root/'user-favorites'/(actor['subject']+'.json') if actor and actor['subject']!='local-owner' else agent.root/'favorites.json'
def favorite_list(agent):return read_json(favorite_path(agent),{'entries':[]})
def favorite(agent,data):
 key=data.get('edition');require(isinstance(key,str) and re.fullmatch('edition:[a-z0-9][a-z0-9-]{1,95}',key),'Choose a prepared edition.')
 require(type(data.get('saved')) is bool,'Choose whether to save this favorite.')
 value=favorite_list(agent);value['entries']=[r for r in value['entries'] if r['id']!=key]
 if data['saved']:
  require(len(value['entries'])<2000,'The favorites list is full.')
  row=agent.repo.request('/v1/entry?'+urlencode({'id':key}));require(row['type']=='edition' and row['status']=='ready','This edition is unavailable.')
  value['entries'].append({'id':key,'title':row['title'],'category':row['category'],'release':row['release'],'added_at':time.time()})
 atomic_json(favorite_path(agent),value);return value

def close_relay(agent,w):
 from .mariadb_relay import _instances
 active=_instances.pop(str(safe(agent.root,('db-links/' if w.get('database_provider')=='managed' else 'database-sockets/')+w['id'])),None)
 if active:active.stop(w['id']);active.loop.call_soon_threadsafe(active.loop.stop)

def archive(agent,w,data):
 require(data.get('confirm') is True,'Confirm archiving this server.')
 require(w['phase']=='ready','Only a prepared server can be archived.',409)
 engine=agent.engine(w);require(not engine or not engine['State']['Running'],'Stop the server before archiving it.',409)
 require(not agent.busy,'Wait for provisioning to finish.',409)
 if engine:agent.docker.call('DELETE','/containers/'+agent.name(w))
 close_relay(agent,w)
 w.update(phase='archived',archived_at=time.time());agent.write(w);agent.audit(w,'Archived','Files, saves and settings retained; CPU, RAM and port allocation released.')
 from . import nwsync
 nwsync.publish_access(agent,w)
 return {'ok':True,'message':'Archived. Its files are retained and its allocation is released.'}

def restore_preview(agent,w,data):
 require(w['phase']=='archived','This server is not archived.',409);require(not agent.busy,'Wait for provisioning to finish.',409)
 cap=agent.capacity();manifest=read_json(safe(agent.root,'instances/'+w['id']+'/manifest.json'))['manifest'];minimum=manifest['requirements']['memory_gib']
 memory=data.get('memory_gib',max(w['memory_gib'],minimum));cpus=data.get('cpus') or next(iter(cap['core_slots']),None);port=data.get('port') or cap['next_port']
 require(type(memory) is int and minimum<=memory<=cap['memory_available_gib'],'Choose enough available RAM.')
 require(cpus in cap['core_slots'],'Choose an available physical core.')
 require(type(port) is int and (port==5121 if agent.config.get('single_game_port') else 1024<=port<=65535 and port not in cap['used_ports']),'This installation uses UDP 5121 for one active world at a time.')
 proof=secrets.token_hex(16);record={'kind':'restore','id':w['id'],'world_revision':checksum(w),'memory_gib':memory,'cpus':cpus,'port':port,'expires':time.time()+600}
 atomic_json(agent.root/'plans'/(proof+'.json'),record)
 return {'proof':proof,'name':w['name'],'memory_gib':memory,'cpus':cpus,'port':port,'message':'Retained saves will be used. Restore leaves the server stopped.'}

def restore(agent,w,data):
 proof=data.get('proof');require(data.get('confirm') is True and isinstance(proof,str) and re.fullmatch('[a-f0-9]{32}',proof),'Confirm the restore review.')
 path=safe(agent.root,'plans/'+proof+'.json');record=read_json(path)
 require(record and record.get('kind')=='restore' and record['id']==w['id'] and record['expires']>time.time() and record['world_revision']==checksum(w),'This restore review expired. Review again.',409)
 cap=agent.capacity();require(record['cpus'] in cap['core_slots'] and (agent.config.get('single_game_port') or record['port'] not in cap['used_ports']) and record['memory_gib']<=cap['memory_available_gib'],'Capacity changed. Review again.',409)
 for field in ('cpus','memory_gib','port'):w[field]=record[field]
 w['phase']='ready';w.pop('archived_at',None);agent.write(w);remove_json(path);agent.audit(w,'Restored','New resources allocated; server remains stopped.')
 from . import nwsync
 nwsync.publish_access(agent,w)
 return {'ok':True,'message':'Server restored and stopped. Start it when ready.'}

def delete(agent,w,data):
 require(data.get('confirm') is True and data.get('name')==w['name'],'Type the exact server name to confirm permanent deletion.')
 require(not agent.busy,'Wait for provisioning to finish.',409)
 engine=agent.engine(w);require(not engine or not engine['State']['Running'],'Stop the server before deleting it.',409)
 from . import managed_database
 if w.get('database_provider')=='managed':close_relay(agent,w);managed_database.remove(agent,w)
 root=safe(agent.root,'instances/'+w['id']);record=safe(agent.root,'worlds/'+w['id']+'.json')
 if engine:agent.docker.call('DELETE','/containers/'+agent.name(w))
 # Prevent historical failed jobs from recreating an explicitly deleted instance.
 for path in json_paths(agent.root/'jobs','*.json'):
  job=read_json(path)
  if job['world']==w['id']:job.update(state='deleted',message='Instance permanently deleted.',deleted_at=time.time());job.pop('plan',None);atomic_json(path,job)
 for path in json_paths(agent.root/'plans','*.json'):
  plan=read_json(path)
  if plan.get('id')==w['id']:remove_json(path)
 relay=safe(agent.root,('db-links/' if w.get('database_provider')=='managed' else 'database-sockets/')+w['id'])
 close_relay(agent,w)
 if root.exists():shutil.rmtree(root)
 if relay.exists():shutil.rmtree(relay)
 public=safe(agent.root,'public-nwsync/'+w['id'])
 if public.exists():shutil.rmtree(public)
 purge_json(root);remove_json(record);agent.audit(w,'Deleted','Local instance data and assigned managed database removed. Shared repository and external databases retained.')
 return {'ok':True,'message':'Local instance deleted. Shared downloads remain available for reuse.'}

def cache_inventory(agent):
 referenced=set();instances=[]
 def refs(result):
  for f in result.get('manifest',{}).get('files',[])+result.get('manifest',{}).get('requirements',{}).get('client_files',[]):referenced.add(f['sha256'])
 for path in json_paths(agent.root/'local-modules','*/record.json'):
  row=read_json(path);refs(row.get('manifest',{}))
  for item in row.get('uploads',[])+row.get('files',[]):
   if item.get('sha256'):referenced.add(item['sha256'])
 for path in sorted(json_paths(agent.root/'worlds','*.json')):
  w=read_json(path);result=read_json(safe(agent.root,'instances/'+w['id']+'/manifest.json'),{});refs(result)
  instances.append({'id':w['id'],'name':w['name'],'edition':w['edition'],'phase':w['phase'],'bytes':result.get('manifest',{}).get('bytes',0)})
 for path in json_paths(agent.root/'jobs','*.json'):
  row=read_json(path)
  if row.get('state') in ('running','failed','interrupted'):refs(row.get('plan',{}).get('manifest',{}))
 for path in json_paths(agent.root/'plans','*.json'):
  row=read_json(path)
  if row.get('expires',0)>time.time():refs(row.get('manifest',{}))
 files=[];root=safe(agent.root,'cache')
 if root.exists():
  for folder in root.iterdir():
   if not re.fullmatch('[a-f0-9]{2}',folder.name):continue
   require(not folder.is_symlink() and folder.is_dir(),'Unsafe cache directory.',409)
   for path in folder.iterdir():
    if not re.fullmatch('[a-f0-9]{64}(?:[.]part)?',path.name):continue
    require(not path.is_symlink() and path.is_file(),'Unsafe cache file.',409)
    sha=path.name[:64];require(sha.startswith(folder.name),'Invalid cache location.')
    files.append((path,path.stat().st_size,sha not in referenced))
 return {'instances':instances,'files':len(files),'bytes':sum(f[1] for f in files),'unused_files':sum(f[2] for f in files),'unused_bytes':sum(f[1] for f in files if f[2]),'busy':agent.busy},files

def prune(agent,data):
 require(data.get('confirm') is True,'Confirm removing unused downloads.');require(not agent.busy,'Wait for provisioning to finish before cleaning downloads.',409)
 report,files=cache_inventory(agent)
 for path,_,unused in files:
  if unused:path.unlink()
 agent.audit(None,'Unused downloads removed',str(report['unused_files'])+' cache files removed.')
 return {'ok':True,'files_removed':report['unused_files'],'bytes_removed':report['unused_bytes']}

"""Read-only release checks against the fixed official distribution endpoint."""
import json,re,time,shlex
from . import release_io,provenance
from .common import Fault,require,read_json,atomic_json
URL=release_io.LATEST
def version(value):
 require(isinstance(value,str) and re.fullmatch('[0-9]{1,4}[.][0-9]{1,4}[.][0-9]{1,4}',value),'Invalid release version.');return tuple(map(int,value.split('.')))
def check(agent,installed,force=False):
 require(agent.update_lock.acquire(blocking=False),'A release check is already running. Try again shortly.',429)
 try:return _check(agent,installed,force)
 finally:agent.update_lock.release()
def _check(agent,installed,force=False):
 path=agent.root/'release-check.json';saved=read_json(path,{})
 if saved and time.time()-saved.get('checked_at',0)<(30 if force or saved.get('error') else 3600):result=dict(saved)
 else:
  try:
   value=release_io.metadata(json.loads(release_io.download(URL,16384)))
   result={'latest':value['version'],'checked_at':time.time(),'notes':value['notes'],'artifact':value,'error':None};atomic_json(path,result)
  except (OSError,ValueError,Fault):
   result=saved|{'checked_at':time.time(),'error':'Could not check for updates. Your installed client remains usable.'};atomic_json(path,result)
 result['installed']=installed;result['available']=bool(result.get('latest') and version(result['latest'])>version(installed))
 result['command']='git clone https://github.com/Stille-Vande/worldkeeper-client.git\ncd worldkeeper-client\npython3 install.py'
 prefix=agent.config.get('host_data','/opt/worldkeeper/data').rsplit('/',1)[0]
 if prefix!='/opt/worldkeeper':result['command']+=' --prefix '+shlex.quote(prefix)
 result['website']='https://client.dungeon-master.ai';result['repository']=release_io.REPOSITORY;result['provenance']=provenance.inspect();return result

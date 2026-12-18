"""Read-only release checks against the fixed official distribution endpoint."""
import json,re,time,shlex
import requests
from .common import Fault,require,read_json,atomic_json
URL='https://client.dungeon-master.ai/releases/latest.json'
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
   with requests.Session() as http:
    http.trust_env=False
    with http.get(URL,headers={'User-Agent':'Worldkeeper/'+installed},timeout=(10,20),allow_redirects=False,stream=True) as response:
     require(response.status_code==200,'Release information is temporarily unavailable.',503);raw=bytearray()
     for block in response.iter_content(4096):
      require(len(raw)+len(block)<=16384,'Invalid release response.');raw.extend(block)
     value=json.loads(raw);require(isinstance(value,dict),'Invalid release information.');version(value.get('version'))
   require(value.get('filename')=='worldkeeper-client-'+value['version']+'.tar.gz' and re.fullmatch('[a-f0-9]{64}',value.get('sha256','')) and type(value.get('bytes')) is int and 0<value['bytes']<=64*1024**2 and value.get('platform')=='linux-x86_64','Invalid release information.')
   notes=value.get('notes',[]);require(isinstance(notes,list) and len(notes)<=20 and all(isinstance(s,str) and len(s)<=500 for s in notes),'Invalid release notes.')
   result={'latest':value['version'],'checked_at':time.time(),'notes':notes,'error':None};atomic_json(path,result)
  except (requests.RequestException,ValueError,Fault):
   result=saved|{'checked_at':time.time(),'error':'Could not check for updates. Your installed client remains usable.'};atomic_json(path,result)
 result['installed']=installed;result['available']=bool(result.get('latest') and version(result['latest'])>version(installed))
 result['command']='wget -O install.py https://client.dungeon-master.ai/install.py\nsudo python3 install.py'
 prefix=agent.config.get('host_data','/opt/worldkeeper/data').rsplit('/',1)[0]
 if prefix!='/opt/worldkeeper':result['command']+=' --prefix '+shlex.quote(prefix)
 result['website']='https://client.dungeon-master.ai';return result

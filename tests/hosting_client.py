"""Portable client tests use owned state, fake Docker and fake HTTP only."""
import hashlib,json,os,secrets,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'client'))
from worldkeeper.agent import Agent,LABEL
from worldkeeper.common import Fault,atomic_json,checksum
from worldkeeper.downloads import Repository,validate_manifest
from worldkeeper import web,access,passwords
FIXTURE_PASSWORD="owned fixture passphrase"
FIXTURE_HASH=passwords.create(FIXTURE_PASSWORD,FIXTURE_PASSWORD)

class Docker:
 def __init__(self):self.value=None;self.body=None
 def inspect(self,name):return self.value
 def call(self,method,path,body=None,**kw):
  if path=='/containers/json?all=1':return []
  if '/create?' in path:self.body=body;self.value={'Config':{'Labels':body['Labels']},'State':{'Running':False,'Status':'created'}}
  elif path.endswith('/start'):self.value['State'].update(Running=True,Status='running')
  elif '/stop?' in path:self.value['State'].update(Running=False,Status='exited')
  elif method=='DELETE':self.value=None
  return {}
 def bridge(self,*args):return {'players':[]}

class Client(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
  atomic_json(self.root/'installation.json',{'id':'0123456789ab','host_data':str(self.root),'engine_image':'owned-fixture','network':'none'});self.docker=Docker();self.agent=Agent(self.root,self.docker)
 def admin_session(self):
  row={'subject':'local-'+'a'*32,'username':'admin','password_hash':FIXTURE_HASH,'credential_revision':1,'label':'Owned administrator','role':'administrator','permissions':list(access.ROLES['administrator']),'worlds':'*','enabled':True,'created_at':1,'last_seen':1,'revision':1};atomic_json(access.user_path(self.agent,row['subject']),row);return access.new_session(self.agent,access.public_user(row))
 def test_provisioning_uses_catalog_title_without_modifying_resources(self):
  from worldkeeper import library
  key='edition:original-owned-1234';config={'module':'Bitter Harvest v2_8.mod','nwnx_enabled':False}
  req={'config':config,'plugins':{},'database':'native','memory_gib':4}
  manifest={'schema':'worldkeeper.manifest/v1','entity_id':key,'audience':'server','files':[],'bytes':0,'requirements':req,'blockers':[]}
  result={'manifest':manifest,'sha256':checksum(manifest)}
  entry={'id':key,'type':'edition','title':'Bitter Harvest','downloads':[{'audience':'server','ready':True,'requirements':req}]}
  def request(path):return entry if path.startswith('/v1/entry?') else result
  before=json.dumps(result,sort_keys=True)
  with patch.object(self.agent.repo,'request',side_effect=request),patch.object(self.agent.repo,'fetch',side_effect=AssertionError('Metadata must not download content')):
   defaults=library.provisioning_defaults(self.agent,{'edition':key});self.assertEqual(defaults['name'],'Bitter Harvest');self.assertFalse(list((self.root/'plans').iterdir()));self.assertFalse(list((self.root/'worlds').iterdir()))
   with patch.object(self.agent,'capacity',return_value={'core_slots':[[6,26]],'memory_available_gib':8,'used_ports':[],'next_port':5399}):
    plan=self.agent.plan({'edition':key});self.assertEqual(plan['name'],'Bitter Harvest');self.assertTrue(plan['id'].startswith('bitter-harvest-'))
    plan=self.agent.plan({'edition':key,'name':'Friends night'});self.assertEqual(plan['name'],'Friends night')
   self.assertEqual(json.dumps(result,sort_keys=True),before);self.assertIsNone(self.docker.value)
   entry['title']='Long title '*12;self.assertLessEqual(len(library.provisioning_defaults(self.agent,{'edition':key})['name']),64)
   entry['id']='edition:different'
   with self.assertRaises(Fault):library.provisioning_defaults(self.agent,{'edition':key})
   with self.assertRaises(Fault):library.provisioning_defaults(self.agent,{'edition':'https://untrusted.invalid'})
 def test_retired_repository_credentials_and_authentication_removed(self):
  for name in ('repository.json','connection-pending.json'):
   atomic_json(self.root/name,{'retired':'owned fixture'})
  agent=Agent(self.root,self.docker)
  for name in ('repository.json','connection-pending.json'):
   self.assertFalse((self.root/name).exists())
  with patch.object(agent.repo,'request',side_effect=AssertionError('Remote authentication is removed')):
   for action in ('connect_start','connect_poll','disconnect'):
    with self.assertRaises(Fault):agent.dispatch(action,{})
 def world(self):
  w={'id':'owned-world','name':'Fixture','phase':'ready','cpus':[6,26],'port':5399,'memory_gib':1,'database':'sqlite','plugins':['Administration'],'config':{'module':'Owned.mod','server_name':'Owned world','max_players':8,'pvp':1,'difficulty':3,'min_level':1,'max_level':40,'public_server':False,'enforce_legal':False,'item_level':False,'dm_password':'synthetic-dm','admin_password':'synthetic-admin','nwnx_enabled':True},'edition':'edition:owned'}
  self.agent.write(w);home=self.root/'instances/owned-world/home';home.mkdir(parents=True);return w
 def test_game_container_is_owned_restricted_and_uses_sleep(self):
  w=self.world();self.agent.start(w);body=self.docker.body;self.assertEqual(body['Labels'][LABEL],'0123456789ab');self.assertTrue(body['HostConfig']['ReadonlyRootfs']);self.assertEqual(body['HostConfig']['CapDrop'],['ALL']);self.assertEqual(body['HostConfig']['PortBindings']['5399/udp'][0]['HostPort'],'5399')
  import tomlkit
  value=tomlkit.parse((self.root/'instances/owned-world/home/settings.tml').read_text());self.assertEqual(value['server']['tweaks']['power-saving']['clients-required-to-disable'],255)
  self.assertFalse(any('/var/run/docker.sock' in s for s in body['HostConfig']['Binds']))
 def test_catalog_plugin_map_preserves_log_levels_and_restrictions(self):
  from worldkeeper.agent import validate_plugins
  validate_plugins({});validate_plugins(['Administration'])
  for plugins in ({'SQL':{'log_level':True}},{'SQL':{'extra':'unsafe'}},{'Ruby':{'log_level':4}}):
   with self.assertRaises(Fault):validate_plugins(plugins)
  w=self.world();w['plugins']={'Administration':{'log_level':3}};self.agent.start(w)
  self.assertIn('NWNX_ADMINISTRATION_LOG_LEVEL=3',self.docker.body['Env'])
 def test_other_container_ownership_is_never_mutated(self):
  w=self.world();self.docker.value={'Config':{'Labels':{LABEL:'another-installation'}},'State':{'Running':True}}
  with self.assertRaises(Fault):self.agent.stop(w,True)
  self.assertTrue(self.docker.value['State']['Running'])
 def test_game_files_cannot_redirect_settings_writes_outside_instance(self):
  w=self.world();home=self.root/'instances/owned-world/home';canary=self.root/'private-canary';canary.write_text('protected')
  (home/'settings.tml').symlink_to(canary)
  with self.assertRaises(Fault):self.agent.start(w)
  self.assertEqual(canary.read_text(),'protected');(home/'settings.tml').unlink()
  (home/'.settings.tmp').symlink_to(canary);self.agent.prepare_settings(w);self.assertEqual(canary.read_text(),'protected')
 def test_stop_checks_players_and_rejects_unacknowledged_interruption(self):
  w=self.world();self.agent.start(w)
  with patch.object(self.agent,'live',return_value={'players':1}):
   with self.assertRaises(Fault):self.agent.stop(w)
   self.assertTrue(self.docker.value['State']['Running']);self.agent.stop(w,True);self.assertFalse(self.docker.value['State']['Running'])
 def test_overview_never_exposes_repository_or_game_credentials(self):
  self.world();atomic_json(self.root/'repository.json',{'access_token':'secret-repository-token','expires':time.time()+300});value=self.agent.overview();text=json.dumps(value)
  for secret in ('secret-repository-token','synthetic-dm','synthetic-admin'):self.assertNotIn(secret,text)
 def test_server_seed_cannot_be_a_player_file_or_escape_local_root(self):
  f={'path':'../private.json','sha256':'a'*64,'md5':'b'*32,'bytes':3};m={'schema':'worldkeeper.manifest/v1','audience':'server','files':[f],'bytes':3,'requirements':{},'blockers':[]}
  with self.assertRaises(Fault):validate_manifest({'sha256':checksum(m),'manifest':m})
  m['files'][0]['path']='hak/a.hak';m['audience']='client'
  with self.assertRaises(Fault):validate_manifest({'sha256':checksum(m),'manifest':m})
 def test_checksum_failure_does_not_publish_cache_object(self):
  class Response:
   status_code=200;headers={}
   def __enter__(self):return self
   def __exit__(self,*args):pass
   def iter_content(self,n):yield b'bad'
  repo=Repository(self.root/'cache');info={'sha256':hashlib.sha256(b'yes').hexdigest(),'md5':hashlib.md5(b'yes').hexdigest(),'bytes':3}
  with patch.object(repo.http,'get',return_value=Response()),self.assertRaises(Fault):repo.fetch(info)
  self.assertFalse(list((self.root/'cache').rglob('*.part')));self.assertFalse((self.root/'cache'/info['sha256'][:2]/info['sha256']).exists())
 def test_partial_download_resumes_and_reuses_verified_content(self):
  content=b'owned-payload';info={'sha256':hashlib.sha256(content).hexdigest(),'md5':hashlib.md5(content).hexdigest(),'bytes':len(content)};repo=Repository(self.root/'cache');target=repo.cache/info['sha256'][:2]/info['sha256'];target.parent.mkdir(parents=True);target.with_suffix('.part').write_bytes(content[:5])
  class Response:
   status_code=206;headers={'Content-Range':'bytes 5-12/13'}
   def __enter__(self):return self
   def __exit__(self,*args):pass
   def iter_content(self,n):yield content[5:]
  with patch.object(repo.http,'get',return_value=Response()) as get:
   self.assertEqual(repo.fetch(info).read_bytes(),content);self.assertEqual(get.call_args.kwargs['headers']['Range'],'bytes=5-');self.assertEqual(repo.fetch(info),target);self.assertEqual(get.call_count,1)
 def test_public_manifest_and_file_need_no_token(self):
  content=b'owned-public-payload';info={'sha256':hashlib.sha256(content).hexdigest(),'md5':hashlib.md5(content).hexdigest(),'bytes':len(content)};repo=Repository(self.root/'cache')
  class Response:
   status_code=200;headers={}
   def __enter__(self):return self
   def __exit__(self,*args):pass
   def iter_content(self,n):yield content
  with patch.object(repo.http,'get',return_value=Response()) as get:self.assertEqual(repo.fetch(info).read_bytes(),content)
  self.assertNotIn('Authorization',get.call_args.kwargs['headers'])
  class Manifest(Response):
   def iter_content(self,n):yield b'{"manifest":{},"sha256":"owned"}'
  with patch.object(repo.http,'request',return_value=Manifest()) as request:self.assertEqual(repo.request('/v1/manifest?id=edition:owned&audience=server')['sha256'],'owned')
  self.assertNotIn('Authorization',request.call_args.kwargs['headers'])
  self.assertEqual(request.call_args.args[0],'GET')
  with patch.object(repo.http,'request',side_effect=AssertionError('No remote authentication request')):
   for path in ('/v1/auth/device','/v1/auth/token'):
    with self.assertRaises(Fault):repo.request(path)

class Web(unittest.TestCase):
 def setUp(self):
  from types import SimpleNamespace
  from worldkeeper import access
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);(self.root/'admin.key').write_text('owned-access-key');atomic_json(self.root/'web.json',{'hosts':['127.0.0.1','localhost'],'port':5121});self.auth=patch.object(web,'AUTH',self.root);self.auth.start();self.addCleanup(self.auth.stop);web.attempts.clear();self.client=web.app.test_client();self.base='http://127.0.0.1:5121';self.worker=SimpleNamespace(root=self.root/'worker',audit=lambda *a:None);self.operations=[]
  def rpc(action,data):
   if action.startswith('auth_'):return access.authenticate(self.worker,action,data,web.request.cookies.get('worldkeeper',''))
   self.operations.append(action);return {'ok':True}
  self.rpc=patch.object(web,'call',side_effect=rpc);self.rpc.start();self.addCleanup(self.rpc.stop)
 def post(self,path,data,**headers):return self.client.post(path,base_url=self.base,json=data,headers={'Origin':self.base}|headers)
 def login(self):
  grant=self.post('/api/unlock',{'key':'owned-access-key'});self.assertEqual(grant.status_code,200);self.assertNotIn('actor',grant.json)
  response=self.post('/api/setup',{'username':'admin','password':FIXTURE_PASSWORD,'password_confirm':FIXTURE_PASSWORD},**{'X-CSRF-Token':grant.json['csrf']});self.assertEqual(response.status_code,200);return response.json['csrf']
 def test_host_origin_login_and_csrf_boundaries(self):
  self.assertEqual(self.client.get('/',base_url='http://attacker.invalid:5121').status_code,400)
  self.assertEqual(self.post('/api/unlock',{'key':'owned-access-key'},Origin='http://attacker.invalid').status_code,403)
  csrf=self.login()
  self.assertEqual(self.post('/api/start',{'id':'owned'}).status_code,403);self.assertFalse(self.operations)
  self.assertEqual(self.post('/api/start',{'id':'owned'},**{'X-CSRF-Token':csrf}).status_code,200)
  self.assertEqual(self.post('/api/docker_exec',{},**{'X-CSRF-Token':csrf}).status_code,404)
 def test_all_administration_operations_require_local_authentication_and_csrf(self):
  actions=['transfer_export','transfer_begin','transfer_review','transfer_import','transfer_remove','settings_preview','settings_apply','credentials','allocation','archive','restore_preview','restore','delete_instance','favorite','cache_prune','chapter','broadcast','save_players','kick','backup_create','backup_restore','backup_delete','user_save','user_revoke_sessions']
  for action in actions:self.assertIn(self.post('/api/'+action,{}).status_code,(401,403))
  self.assertFalse(self.operations);csrf=self.login()
  for action in actions:
   self.assertEqual(self.post('/api/'+action,{}).status_code,403)
   self.assertEqual(self.post('/api/'+action,{},Origin='https://attacker.invalid',**{'X-CSRF-Token':csrf}).status_code,403)
   self.assertEqual(self.post('/api/'+action,{},**{'X-CSRF-Token':csrf}).status_code,200)
 def test_catalog_frames_exclude_private_content_packs(self):
  response=self.client.get('/',base_url=self.base);policy=response.headers['Content-Security-Policy']
  frames=next(part.strip() for part in policy.split(';') if part.strip().startswith('frame-src '))
  self.assertEqual(set(frames.split()[1:]),{'https://worlds.dungeon-master.ai','https://adventures.dungeon-master.ai'})
  self.assertNotIn(b'data-view="assets"',response.data);self.assertNotIn(b'data-view="cep"',response.data)
if __name__=='__main__':unittest.main()

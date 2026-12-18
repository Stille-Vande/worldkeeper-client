"""Local import fixtures: bounded archives, offline provisioning and private player files."""
import hashlib,io,json,os,stat,struct,time,unittest,zipfile
from pathlib import Path
from unittest.mock import patch,Mock
from tests.hosting_client import Client,Web as BaseWeb
from worldkeeper import local_modules as local,library,web
from worldkeeper.common import Fault,checksum,read_json
from tests.gff_fixture import Node,Field,dumps

def archive_bytes(kind,entries):
 count=len(entries);dataoff=160+count*32;keys=b'';resources=b'';data=b''
 for index,(name,typ,raw) in enumerate(entries):
  keys+=struct.pack('<16sIHH',name.encode(),index,typ,0);resources+=struct.pack('<II',dataoff+len(data),len(raw));data+=raw
 return struct.pack('<4s4s9I116s',kind,b'V1.0',0,0,count,160,160,160+24*count,126,1,0xffffffff,b'\0'*116)+keys+resources+data

def module_bytes(haks=(),tlk=''):
 node=Node(0,[('Mod_HakList',Field(15,[Node(0,[('Mod_Hak',Field(10,h))]) for h in haks])),('Mod_CustomTlk',Field(10,tlk))]);return archive_bytes(b'MOD ',[('module',2014,dumps(b'IFO ',node))])
def zip_bytes(entries):
 b=io.BytesIO()
 with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
  for name,raw in entries:z.writestr(name,raw)
 return b.getvalue()

class Local(Client):
 def create(self,title='Owned PW'):return local.create(self.agent,{'title':title})['id']
 def upload(self,key,name,raw):
  ticket=local.begin_upload(self.agent,{'id':key,'name':name,'bytes':len(raw)})
  if raw:local.upload(self.agent,key,ticket['upload'],0,raw)
  return ticket['upload']
 def scan(self,key):
  local.scan(self.agent,{'id':key});end=time.time()+10
  while self.agent.busy and time.time()<end:time.sleep(.01)
  self.assertFalse(self.agent.busy);return local.detail(self.agent,{'id':key})
 def prepare(self,entries=None):
  key=self.create();self.upload(key,'owned.zip',zip_bytes(entries or [('modules/Owned.mod',module_bytes())]));result=self.scan(key);self.assertEqual(result['state'],'review',result['message']);return key,result
 def save(self,key,detail,**data):return local.finalize(self.agent,{'id':key,'revision':detail['revision'],'module':'owned.mod','database':'sqlite','files':{},'confirm':True,**data})
 def test_personal_module_provisions_offline_and_never_starts(self):
  key,detail=self.prepare();self.save(key,detail)
  cap={'core_slots':[[6,26]],'memory_available_gib':4,'next_port':5399,'used_ports':[]}
  with patch.object(self.agent,'capacity',return_value=cap),patch.object(self.agent.repo,'request',side_effect=AssertionError('No central request for private files')),patch.object(self.agent.repo,'fetch',side_effect=AssertionError('No remote fetch')):
   plan=self.agent.plan({'edition':'local:'+key,'memory_gib':2});job=self.agent.provision({'proof':plan['proof'],'confirm':True});end=time.time()+10
   while self.agent.busy and time.time()<end:time.sleep(.01)
  w=self.agent.world(plan['id']);self.assertEqual(w['phase'],'ready');self.assertIsNone(self.docker.value);self.assertEqual(w['database'],'sqlite');self.assertEqual((self.root/'instances'/w['id']/'home/modules/owned.mod').read_bytes(),module_bytes())
  self.assertTrue(plan['player_files'].startswith('/api/local-player-files/'));self.assertEqual(read_json(self.root/'jobs'/(job['job']+'.json'))['state'],'complete')
 def test_dependency_preflight_requires_both_server_and_player_haks(self):
  key,detail=self.prepare([('modules/Owned.mod',module_bytes(['owned'],'owned'))])
  with self.assertRaisesRegex(Fault,'Missing dependencies'):self.save(key,detail)
  self.upload(key,'owned.hak',archive_bytes(b'HAK ',[]));self.upload(key,'owned.tlk',struct.pack('<4s4sIII',b'TLK ',b'V3.0',0,0,20));detail=self.scan(key)
  hak=next(r for r in detail['files'] if r['destination']=='hak/owned.hak')
  with self.assertRaisesRegex(Fault,'both server and players'):self.save(key,detail,files={hak['id']:{'audience':'server'}})
  self.save(key,detail);m=local.manifest(self.agent,key)['manifest'];self.assertEqual({f['path'] for f in m['requirements']['client_files']},{'hak/owned.hak','tlk/owned.tlk'})
 def test_unsafe_archives_are_rejected_without_writing_outside_import(self):
  for name in ('../escape.mod','/absolute.mod','modules/../../escape.mod'):
   key=self.create();self.upload(key,'bad.zip',zip_bytes([(name,module_bytes())]));report=self.scan(key);self.assertEqual(report['state'],'failed');self.assertFalse((self.root/'escape.mod').exists())
  b=io.BytesIO();info=zipfile.ZipInfo('modules/link.mod');info.create_system=3;info.external_attr=(stat.S_IFLNK|0o777)<<16
  with zipfile.ZipFile(b,'w') as z:z.writestr(info,'/etc/passwd')
  key=self.create();self.upload(key,'symlink.zip',b.getvalue());self.assertEqual(self.scan(key)['state'],'failed')
 def test_scripts_plugins_and_player_data_stay_out_of_install_and_client_zip(self):
  key,detail=self.prepare([('modules/Owned.mod',module_bytes()),('run.sh',b'not-executed'),('nwnx/plugin.so',b'not-loaded'),('README.txt',b'owned notes'),('servervault/user/private.bic',b'private character'),('database/private.sqlite3',b'SQLite format 3\0private')]);self.save(key,detail)
  m=local.manifest(self.agent,key)['manifest'];paths={f['path'] for f in m['files']};self.assertEqual(paths,{'modules/owned.mod','settings.tml','database/private.sqlite3'});self.assertFalse(m['requirements']['client_files'])
  self.assertEqual(len([f for f in detail['files'] if f['kind']=='reference']),4)
 def test_upload_offsets_limits_and_unfinished_sources(self):
  key=self.create();ticket=local.begin_upload(self.agent,{'id':key,'name':'owned.mod','bytes':10})
  with self.assertRaises(Fault):local.upload(self.agent,key,ticket['upload'],1,b'a')
  with self.assertRaises(Fault):local.scan(self.agent,{'id':key})
  with self.assertRaises(Fault):local.begin_upload(self.agent,{'id':key,'name':'../outside.mod','bytes':10})
  with self.assertRaises(Fault):local.begin_upload(self.agent,{'id':key,'name':'plugin.so','bytes':10})
  local.drop_upload(self.agent,{'id':key,'upload':ticket['upload'],'confirm':True});self.assertFalse(local.read(self.agent,key)['uploads'])
  self.upload(key,'notes.txt',b'');self.assertEqual(self.scan(key)['state'],'review')
 def test_originals_and_imported_assets_are_retained_by_cache_cleanup(self):
  key,detail=self.prepare();self.save(key,detail);report=library.cache_inventory(self.agent)[0];self.assertEqual(report['unused_files'],0)
  row=local.read(self.agent,key);original=local.cache_path(self.agent,row['uploads'][0]['sha256']);self.assertTrue(original.exists());before=original.read_bytes();library.prune(self.agent,{'confirm':True});self.assertEqual(original.read_bytes(),before)
  local.remove(self.agent,{'id':key,'title':'Owned PW','confirm':True});self.assertGreater(library.cache_inventory(self.agent)[0]['unused_files'],0)
 def test_filename_conflicts_and_stale_review_are_rejected(self):
  key,detail=self.prepare([('modules/Owned.mod',module_bytes()),('MODULES/OWNED.MOD',module_bytes(['different']))])
  with self.assertRaisesRegex(Fault,'Two files target'):self.save(key,detail)
  with self.assertRaises(Fault):self.save(key,detail,revision='old')
  second=detail['files'][1];self.save(key,detail,files={second['id']:{'included':False}})
 def test_safe_settings_only_and_explicit_managed_mariadb(self):
  raw=b'[net]\nserverport=9999\n[ruleset.combat]\nsticky-modes=true\n[server.login]\nmax-players=12\n[server]\npassword="private-fixture"\n'
  key,detail=self.prepare([('modules/Owned.mod',module_bytes()),('settings.tml',raw)]);self.save(key,detail,database='mariadb');m=local.manifest(self.agent,key)['manifest'];self.assertEqual(m['requirements']['database'],'mariadb');self.assertEqual(m['requirements']['config']['max_players'],12)
  self.assertIn('SQL',m['requirements']['plugins'])
  info=next(f for f in m['files'] if f['path']=='settings.tml');text=local.asset(self.agent,info).read_text();self.assertIn('sticky-modes = true',text);self.assertNotIn('serverport',text);self.assertNotIn('private-fixture',text)
 def test_client_only_cache_is_kept_for_provisioned_world_after_source_removed(self):
  key,detail=self.prepare([('modules/Owned.mod',module_bytes()),('music/owned.bmu',b'owned music')]);music=next(f for f in detail['files'] if f['source'].endswith('.bmu'));self.save(key,detail,files={music['id']:{'audience':'client'}})
  result=local.manifest(self.agent,key);w=self.world();w['edition']='local:'+key;self.agent.write(w)
  from worldkeeper.common import atomic_json
  atomic_json(self.root/'instances'/w['id']/'manifest.json',result);local.remove(self.agent,{'id':key,'title':'Owned PW','confirm':True});library.prune(self.agent,{'confirm':True})
  files=local.player_files(self.agent,w['id']);raw=b''.join(local.player_zip(self.agent,files))
  with zipfile.ZipFile(io.BytesIO(raw)) as z:self.assertEqual(z.read('music/owned.bmu'),b'owned music');self.assertNotIn('settings.tml',z.namelist());self.assertNotIn('modules/owned.mod',z.namelist())

class UploadWeb(BaseWeb):
 def test_chunk_upload_requires_local_session_origin_and_csrf(self):
  path='/api/local-upload/'+'a'*32+'/'+'b'*32;headers={'Content-Type':'application/octet-stream','X-Upload-Offset':'0','Origin':self.base}
  with patch.object(web,'UnixHTTP',side_effect=AssertionError('Must reject first')):
   self.assertEqual(self.client.post(path,base_url=self.base,data=b'owned',headers=headers).status_code,401)
   csrf=self.login()
   self.assertEqual(self.client.post(path,base_url=self.base,data=b'owned',headers=headers).status_code,403)
   self.assertEqual(self.client.post(path,base_url=self.base,data=b'owned',headers=headers|{'X-CSRF-Token':csrf,'Origin':'https://bad.invalid'}).status_code,403)
  response=Mock(status=200);response.read.return_value=b'{"offset":70000,"complete":true}';connection=Mock();connection.getresponse.return_value=response
  with patch.object(web,'UnixHTTP',return_value=connection):
   r=self.client.post(path,base_url=self.base,data=b'x'*70000,headers=headers|{'X-CSRF-Token':csrf});self.assertEqual(r.status_code,200)
   sent=connection.request.call_args.args;self.assertEqual(sent[1],'/upload/'+'a'*32+'/'+'b'*32);self.assertEqual(len(sent[2]),70000)
  self.client.post('/api/lock',base_url=self.base,json={},headers={'Origin':self.base,'X-CSRF-Token':csrf})
  self.assertEqual(self.client.get('/api/local-player-files/owned-world',base_url=self.base).status_code,401)
if __name__=='__main__':unittest.main()

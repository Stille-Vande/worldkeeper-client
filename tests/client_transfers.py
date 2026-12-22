"""Owned export/import, adversarial ZIPs and uninstall boundaries; no live games."""
import base64,copy,datetime,decimal,hashlib,importlib.util,io,json,os,stat,tempfile,time,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from tests.hosting_client import Client
from worldkeeper import world_archive as archive,transfers,access,settings,library
from worldkeeper.common import Fault,atomic_json,checksum,read_json

class Transfers(Client):
 def test_background_export_retains_actor_attribution(self):
  self.prepared();session=self.admin_session()
  result=self.wait(self.agent.authorized('transfer_export',{'confirm':True},session['token']))
  self.assertEqual(result['state'],'complete')
  events=[read_json(p) for p in (self.root/'history').glob('*.json')]
  event=next(e for e in events if e['action']=='Worlds exported')
  self.assertEqual(event['actor'],session['actor']['subject'])
  self.assertNotIn(session['token'],json.dumps(events))
 def prepared(self):
  w=self.world();w['plugin_overrides']={'Ruby':True,'ServerLogRedirector':False};w['dotnet_assembly']='dotnet/Owned';w['dotnet_new_bootstrap']=False;self.agent.write(w);home=self.root/'instances/owned-world/home'
  content={'modules/Owned.mod':b'original compiled module','hak/owned.hak':b'original hak','tlk/owned.tlk':b'original tlk','servervault/player/hero.bic':b'character progress','database/world.sqlite3':b'original persistence','saves/game.dat':b'saved game'}
  for name,raw in content.items():p=home/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
  m={'schema':'worldkeeper.manifest/v1','audience':'server','files':[],'requirements':{'memory_gib':1,'client_files':[]},'bytes':0,'blockers':[]}
  atomic_json(home.parent/'manifest.json',{'manifest':m,'sha256':checksum(m)});self.agent.prepare_settings(w);return self.agent.world(w['id']),content
 def wait(self,value):
  end=time.time()+10
  while self.agent.busy and time.time()<end:time.sleep(.01)
  self.assertFalse(self.agent.busy);return transfers.record(self.agent,value['id'])
 def exported(self):
  w,content=self.prepared();row=self.wait(transfers.export_start(self.agent,{'id':w['id'],'confirm':True}));self.assertEqual(row['state'],'complete',row)
  return w,content,transfers.download(self.agent,{'transfer':row['id'],'filename':row['exports'][0]['filename']})
 def test_roundtrip_preserves_original_payload_and_imports_new_archived_world(self):
  old,content,path=self.exported();raw=path.read_bytes();before=read_json(self.root/'worlds/owned-world.json')
  row=transfers.begin_import(self.agent,{'bytes':len(raw)});transfers.upload(self.agent,row['id'],0,raw);review=self.wait(transfers.review(self.agent,row));self.assertEqual(review['state'],'review',review)
  result=self.wait(transfers.import_start(self.agent,{'id':row['id'],'name':'Restored fixture','confirm':True}));self.assertEqual(result['state'],'complete',result)
  w=self.agent.world(result['world']);self.assertEqual(w['plugin_overrides'],old['plugin_overrides']);self.assertEqual(w['dotnet_assembly'],old['dotnet_assembly']);self.assertFalse(w['dotnet_new_bootstrap']);self.assertNotEqual(w['id'],old['id']);self.assertEqual(w['phase'],'archived');self.assertEqual(w['cpus'],[]);self.assertEqual(w['port'],5121);self.assertFalse(w['config']['public_server']);self.assertFalse(w['nwsync']['enabled']);self.assertIsNone(self.docker.value)
  for name,expected in content.items():self.assertEqual((self.root/'instances'/w['id']/'home'/name).read_bytes(),expected)
  self.assertEqual(read_json(self.root/'worlds/owned-world.json'),before)
  self.assertEqual(w['config']['dm_password'],old['config']['dm_password']);self.assertNotEqual(w['config']['admin_password'],old['config']['admin_password'])
  cap={'core_slots':[[2,3]],'memory_available_gib':4,'next_port':5121,'used_ports':[]}
  with patch.object(self.agent,'capacity',return_value=cap):
   plan=library.restore_preview(self.agent,w,{'memory_gib':2});library.restore(self.agent,w,{'proof':plan['proof'],'confirm':True})
  w=self.agent.world(w['id']);self.assertEqual(w['cpus'],[2,3]);self.assertEqual(w['phase'],'ready');self.assertIsNone(self.docker.value)
 def test_running_world_and_external_db_exports_fail_without_removal(self):
  w,_=self.prepared();self.agent.start(w)
  with self.assertRaises(Fault):transfers.export_start(self.agent,{'confirm':True})
  self.agent.stop(w);w['database']='mariadb';w['database_provider']='external';self.agent.write(w)
  row=self.wait(transfers.export_start(self.agent,{'confirm':True}));self.assertEqual(row['state'],'failed');self.assertIn('External database',row['message']);self.assertTrue((self.root/'instances/owned-world/home').is_dir())
 def test_permission_scope_and_transfer_freeze(self):
  actor={'role':'operator','permissions':['world.backups'],'worlds':'*'}
  for action in ('transfer_export','transfer_download','transfer_upload','transfer_import','transfer_list'):
   with self.assertRaises(Fault):access.check(self.agent,actor,action,{})
  admin=self.admin_session()['actor'];access.check(self.agent,admin,'transfer_export',{})
  self.agent.transfer_active=True
  for action in ('start','delete_instance','settings_apply','cache_prune'):
   with self.assertRaisesRegex(Fault,'transfer'):self.agent.dispatch(action,{'id':'owned-world'})
 def test_offsets_closed_uploads_and_delete_does_not_touch_world(self):
  w,_,path=self.exported();raw=path.read_bytes();row=transfers.begin_import(self.agent,{'bytes':len(raw)})
  with self.assertRaises(Fault):transfers.upload(self.agent,row['id'],1,raw)
  transfers.upload(self.agent,row['id'],0,raw);self.wait(transfers.review(self.agent,row))
  with self.assertRaises(Fault):transfers.upload(self.agent,row['id'],len(raw),b'x')
  transfers.remove(self.agent,{'id':row['id'],'confirm':True});self.assertTrue((self.root/'instances'/w['id']).is_dir())
 def test_corrupt_existing_cache_blocks_import_without_touching_original(self):
  old,content,path=self.exported();raw=path.read_bytes();sha=hashlib.sha256(content['hak/owned.hak']).hexdigest();cache=self.root/'cache'/sha[:2]/sha;cache.parent.mkdir(parents=True);cache.write_bytes(b'corrupt existing object')
  row=transfers.begin_import(self.agent,{'bytes':len(raw)});transfers.upload(self.agent,row['id'],0,raw);self.wait(transfers.review(self.agent,row));result=self.wait(transfers.import_start(self.agent,{'id':row['id'],'confirm':True}))
  self.assertEqual(result['state'],'failed');self.assertIn('cache object is damaged',result['message']);self.assertEqual((self.root/'instances'/old['id']/'home/hak/owned.hak').read_bytes(),content['hak/owned.hak']);self.assertEqual(len(list((self.root/'worlds').glob('*.json'))),1)
 def test_bad_checksum_or_hidden_payload_rejected_before_world_creation(self):
  _,_,path=self.exported()
  with zipfile.ZipFile(path) as z:entries={n:z.read(n) for n in z.namelist()}
  for variation in ('checksum','hidden','traversal','symlink','duplicate'):
   bad=self.root/(variation+'.zip')
   with zipfile.ZipFile(bad,'w') as z:
    for name,raw in entries.items():z.writestr(name,raw+b'x' if variation=='checksum' and name.endswith('.mod') else raw)
    if variation=='hidden':z.writestr('instance/hidden',b'unlisted')
    if variation=='traversal':z.writestr('../outside',b'escape')
    if variation=='symlink':
     info=zipfile.ZipInfo('instance/link');info.external_attr=(stat.S_IFLNK|0o777)<<16;z.writestr(info,b'/etc/passwd')
    if variation=='duplicate':z.writestr('WORLDKEEPER-EXPORT.JSON',entries['worldkeeper-export.json'])
   with self.subTest(variation=variation),self.assertRaises(Fault):archive.inspect_archive(bad)
  self.assertFalse((self.root.parent/'outside').exists())
 def test_failed_archive_never_replaces_good_export(self):
  _,_,path=self.exported();before=path.read_bytes()
  with patch.object(archive,'inspect_archive',side_effect=Fault('owned verification failure')),self.assertRaises(Fault):archive.write_archive(path,{},[('instance/a',path)])
  self.assertEqual(path.read_bytes(),before);self.assertFalse(path.with_suffix('.partial').exists())
 def test_database_binary_decimal_and_time_values_roundtrip(self):
  values=[None,7,2.5,'quotes\n\\\t',b'\0\xffbytes',decimal.Decimal('999999999999.123456'),datetime.datetime(2020,1,2,3,4,5),datetime.timedelta(hours=-27,microseconds=-123)]
  restored=[archive.decode_value(json.loads(json.dumps(archive.encode_value(v)))) for v in values]
  self.assertEqual(restored[:6],values[:6]);self.assertEqual(restored[6],'2020-01-02 03:04:05');self.assertEqual(restored[7],'-27:00:00.000123')
 def test_database_external_or_multistatement_ddl_refused(self):
  table={'name':'owned','columns':['id'],'create':'CREATE TABLE IF NOT EXISTS `owned` (`id` int) ENGINE=InnoDB'};archive.validate_tables([table])
  for ddl in (table['create']+'; DROP DATABASE mysql',table['create'].replace('InnoDB','CONNECT'),table['create']+' DATA DIRECTORY=\'/tmp\'',table['create']+' /* comment */'):
   with self.assertRaises((Fault,ValueError)):archive.validate_tables([table|{'create':ddl}])

spec=importlib.util.spec_from_file_location('client_uninstall',Path(__file__).resolve().parents[1]/'client/uninstall.py');uninstall=importlib.util.module_from_spec(spec);spec.loader.exec_module(uninstall)
class Uninstall(unittest.TestCase):
 def test_export_failure_cannot_reach_container_or_data_removal(self):
  with tempfile.TemporaryDirectory() as d:
   base=Path(d);root=base/'installation';root.mkdir();(root/'canary').write_text('keep')
   with patch.object(uninstall.os,'geteuid',return_value=0),patch.object(uninstall,'installation',return_value=(root,{'id':'0123456789ab'})),patch.object(uninstall,'inventory',return_value=([],[],[])),patch.object(uninstall.sys.stdin,'isatty',return_value=True),patch('builtins.input',side_effect=['yes',str(root)]),patch.object(uninstall,'exports',side_effect=RuntimeError('owned export failure')),patch.object(uninstall,'docker') as docker:
    with self.assertRaisesRegex(RuntimeError,'owned export failure'):uninstall.main(['--prefix',str(root),'--backup-dir',str(base/'backups')])
   self.assertEqual((root/'canary').read_text(),'keep');docker.assert_not_called()
 def test_uninstaller_refuses_generic_paths_and_external_bind_data(self):
  for path in ('/','/opt','/home','relative','/opt/../tmp'):
   with self.assertRaises((RuntimeError,FileNotFoundError)):uninstall.installation(path)
  cfg={'id':'0123456789ab','version':'0.7.0'};c={'Id':'owned','Name':'/wkc-owned-agent','Config':{'Labels':{uninstall.LABEL:cfg['id']}},'Mounts':[{'Type':'bind','Source':'/other-data'}]}
  with patch.object(uninstall,'docker',return_value='owned'),patch.object(uninstall,'inspect_all',return_value=[c]),self.assertRaisesRegex(RuntimeError,'outside'):uninstall.inventory(Path('/opt/worldkeeper'),cfg)
 def test_other_installation_is_never_selected(self):
  cfg={'id':'0123456789ab','version':'0.7.0'}
  c={'Id':'other','Image':'sha256:used','Config':{'Labels':{uninstall.LABEL:'another'}},'Mounts':[]}
  network={'Id':'foreign','Labels':{uninstall.LABEL:'another'},'Containers':{'other':{}}}
  def docker(*args):
   if args[0]=='image':return 'worldkeeper-client:0.7.0 sha256:used\nunrelated:latest sha256:other\n'
   return 'id'
  with patch.object(uninstall,'docker',side_effect=docker),patch.object(uninstall,'inspect_all',side_effect=lambda k,ids:[c] if k=='container' else [network]),patch.object(uninstall,'no_mounts'):
   self.assertEqual(uninstall.inventory(Path('/opt/worldkeeper'),cfg),([],[],[]))
 def test_corrupt_export_stops_before_copy_and_removal(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);target=root/'backups';target.mkdir();cfg={'id':'0123456789ab'}
   receipt={'id':'a'*32,'kind':'export','state':'complete','exports':[{'filename':'owned-world.zip','bytes':4,'sha256':'0'*64}]}
   p=root/'data/transfers'/receipt['id']/'owned-world.zip';p.parent.mkdir(parents=True);p.write_bytes(b'bad!')
   with patch.object(uninstall,'maintenance',return_value=receipt),self.assertRaisesRegex(RuntimeError,'checksum'):uninstall.exports(root,cfg,target)
   self.assertTrue(p.exists());self.assertEqual(list(target.iterdir()),[])

if __name__=='__main__':unittest.main()

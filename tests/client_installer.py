"""Database update ownership, outage guards and offline rollback, without Docker."""
import json,sys,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'client'))
import installer_database
from worldkeeper import docker_api

class DatabaseUpgrade(unittest.TestCase):
 def test_failed_replacement_restores_snapshot_and_original_container(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);data=root/'data/managed-database/data';data.mkdir(parents=True);(data/'owned').write_text('original');name='wkc-123456abcdef-mariadb'
   old={'Image':'old','Config':{'Env':['MARIADB_VERSION=1:11.8.9'],'Labels':{'worldkeeper.installation':'123456abcdef','worldkeeper.service':'mariadb'}},'HostConfig':{'NetworkMode':'none'}};containers={name:old};calls=[]
   class Docker:
    def inspect(self,name):return containers.get(name)
    def call(self,method,path,body):
     containers[name]={'Image':'new'};(data/'owned').write_text('failed new runtime');raise RuntimeError('Owned initialization failure')
   def run(*args):
    calls.append(args)
    if args[:2]==('cp','-a'):subprocess.run(args,check=True);return ''
    if args[:3]==('docker','image','inspect'):return json.dumps(['MARIADB_VERSION=1:11.8.10'])
    if args[:2]==('docker','rename'):containers[args[3]]=containers.pop(args[2])
    if args[:2]==('docker','rm'):containers.pop(args[-1],None)
    return ''
   with patch.object(docker_api,'Docker',Docker),self.assertRaises(RuntimeError):installer_database.upgrade(root,{'id':'123456abcdef','database_image':'new','host_data':str(root/'data')},run,lambda *a:None)
   self.assertEqual((data/'owned').read_text(),'original');self.assertEqual(containers,{name:old});self.assertTrue(any(p.read_text()=='failed new runtime' for p in (root/'backups').glob('*/failed-data/owned')))
 def test_other_installations_and_running_games_block_before_outage(self):
  for mismatch in (False,True):
   old={'Image':'old','Config':{'Labels':{'worldkeeper.installation':'other' if mismatch else '123456abcdef','worldkeeper.service':'mariadb'}},'HostConfig':{'NetworkMode':'none'}};calls=[]
   class Docker:
    def inspect(self,name):return old
   def run(*args):calls.append(args);return 'owned-running-game'
   with patch.object(docker_api,'Docker',Docker),self.assertRaises(RuntimeError):installer_database.upgrade(Path('/unused'),{'id':'123456abcdef','database_image':'new'},run,lambda *a:None)
   self.assertFalse(any('stop' in call for call in calls))

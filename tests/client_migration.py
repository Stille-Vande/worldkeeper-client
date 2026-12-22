import importlib.util,io,json,tarfile,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from tests.hosting_client import Client
from worldkeeper import state_store
SPEC=importlib.util.spec_from_file_location('worldkeeper_installer',Path(__file__).resolve().parents[1]/'client/install.py');installer=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(installer)
class Rollback(unittest.TestCase):
 def test_recovery_restores_metadata_and_marks_fresh_reimport(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);backup=root/'state-migration';backup.mkdir();raw=json.dumps({'id':'owned-world','phase':'ready'}).encode()
   with tarfile.open(backup/'legacy-json-1.tar.gz','w:gz') as tar:
    info=tarfile.TarInfo('worlds/owned-world.json');info.size=len(raw);tar.addfile(info,io.BytesIO(raw))
   with patch.object(installer.os,'fchown') as chown:installer.restore_legacy(root)
   self.assertTrue(chown.called);self.assertEqual(json.loads((root/'worlds/owned-world.json').read_text())['phase'],'ready');self.assertEqual(json.loads((backup/'reimport-required.json').read_text()),{'required':True})
 def test_recovery_rejects_payload_and_traversal_members(self):
  for name in ('../outside.json','instances/owned-world/home/database/progress.json'):
   with tempfile.TemporaryDirectory() as temp:
    root=Path(temp);backup=root/'state-migration';backup.mkdir()
    with tarfile.open(backup/'legacy-json-1.tar.gz','w:gz') as tar:
     info=tarfile.TarInfo(name);info.size=2;tar.addfile(info,io.BytesIO(b'{}'))
    with self.assertRaises(RuntimeError):installer.restore_legacy(root)
 def test_only_management_metadata_is_sql_routed(self):
  for name in ('worlds/owned-world.json','local-modules/'+'a'*32+'/record.json','instances/owned-world/settings-history/1.json','users/200000000000000001.json','sessions/'+'a'*64+'.json'):self.assertTrue(state_store.managed_key(name),name)
  for name in ('installation.json','managed-database/root-password','managed-database/management-credential.json','instances/owned-world/home/settings.tml','instances/owned-world/home/database/progress.json','instances/owned-world/progress-backups/1/manifest.json'):self.assertFalse(state_store.managed_key(name),name)
if __name__=='__main__':unittest.main()

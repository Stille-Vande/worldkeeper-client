"""Tracked-source packaging and immutable mirror regression checks."""
import importlib.util,json,os,shutil,subprocess,sys,tarfile,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
import build_release,mirror_release,publish_release
from tests.client_release import metadata

class ReleaseNotes(unittest.TestCase):
 def test_selects_exact_version_and_links_to_versioned_guides(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'CHANGELOG.md').write_text('# Changes\n\n## 1.2.30 — Later\nWrong release\n\n## 1.2.3 — New features\nUseful hosting improvements.\n\n## 1.2.2\nOlder changes\n')
   with patch.object(publish_release,'ROOT',root):notes=publish_release.release_notes('1.2.3')
   self.assertIn('Useful hosting improvements.',notes);self.assertNotIn('Wrong release',notes);self.assertNotIn('Older changes',notes)
   self.assertIn('/blob/v1.2.3/README.md#get-started',notes)
 def test_missing_empty_or_duplicate_section_is_not_published(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   for text in ('## 1.2.30\nAnother release\n','## 1.2.3\n\n','## 1.2.3\nFirst\n## 1.2.3\nSecond\n'):
    (root/'CHANGELOG.md').write_text(text)
    with patch.object(publish_release,'ROOT',root),self.assertRaises(ValueError):publish_release.release_notes('1.2.3')

class Packaging(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  shutil.copytree(ROOT/'client',self.root/'client',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
  for name in ('LICENSE','THIRD_PARTY_NOTICES.md','.gitignore'):shutil.copyfile(ROOT/name,self.root/name)
  self.git('init','-q');self.git('add','.');self.commit()
 def tearDown(self):self.tmp.cleanup()
 def git(self,*args):return subprocess.check_output(['git','-C',str(self.root),*args],stderr=subprocess.STDOUT)
 def commit(self):self.git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-qm','Synthetic source fixture')
 def test_reproducible_tracked_only_payload_records_exact_commit(self):
  (self.root/'client/private-untracked.txt').write_text('must never ship')
  info=build_release.build(self.root);archive=self.root/'dist'/info['filename'];original=archive.read_bytes()
  again=build_release.build(self.root);self.assertEqual(original,archive.read_bytes());self.assertEqual(info,again)
  with tarfile.open(archive,'r:gz') as tar:
   self.assertNotIn('worldkeeper-client/private-untracked.txt',tar.getnames())
   source=json.loads(tar.extractfile('worldkeeper-client/release-source.json').read())
   self.assertEqual(source['commit'],self.git('rev-parse','HEAD').decode().strip());self.assertEqual(source['version'],info['version'])
  self.assertFalse((self.root/'dist/install.sh').exists())
  compile((self.root/'dist/install.py').read_text(),'<standalone Python installer>','exec')
  self.assertEqual((self.root/'dist/uninstall.py').read_bytes(),(ROOT/'client/uninstall.py').read_bytes())
 def test_dirty_tracked_source_and_symlinks_are_rejected(self):
  path=self.root/'client/install.py';path.write_text(path.read_text()+'\n# uncommitted\n')
  with self.assertRaisesRegex(ValueError,'Commit'):build_release.build(self.root)
  self.git('checkout','--','client/install.py');(self.root/'client/unsafe').symlink_to('/outside');self.git('add','client/unsafe');self.commit()
  with self.assertRaisesRegex(ValueError,'regular'):build_release.build(self.root)
 def test_release_requires_exact_commit_and_unchanged_asset_hashes(self):
  info=build_release.build(self.root);folder=self.root/'dist';(folder/(info['filename']+'.sigstore.json')).write_text('{}')
  with patch.object(publish_release.release_verify,'verify',return_value={'status':'VERIFIED'}) as verify:
   publish_release.validate(folder,info['commit']);self.assertEqual(verify.call_count,2)
   with self.assertRaisesRegex(ValueError,'exact workflow'):publish_release.validate(folder,'b'*40)
   (folder/'install.py').write_text('changed')
   with self.assertRaisesRegex(ValueError,'Changed release'):publish_release.validate(folder,info['commit'])
 def test_mirror_retains_github_bytes_and_refuses_replacement(self):
  info=build_release.build(self.root);folder=self.root/'dist';(folder/(info['filename']+'.sigstore.json')).write_text('{}')
  files={p.name:p.read_bytes() for p in folder.iterdir()};destination=self.root/'mirror';static=self.root/'static';static.mkdir();(static/'install.sh').write_text('retired bootstrap')
  def download(url,limit,path=None,*args,**kwargs):
   raw=files[url.rsplit('/',1)[1]]
   if path:path.write_bytes(raw)
   return raw
  with patch.object(mirror_release.release_io,'download',side_effect=download),patch.object(publish_release.release_verify,'verify',return_value={'status':'VERIFIED'}):
   mirror_release.mirror(destination,static,info['version']);mirror_release.mirror(destination,static,info['version'])
   for name in ('install.py','uninstall.py'):self.assertEqual((static/name).read_bytes(),files[name])
   self.assertFalse((static/'install.sh').exists())
   self.assertEqual((destination/info['filename']).read_bytes(),files[info['filename']]);self.assertEqual((destination/'latest.json').read_bytes(),files['release.json'])
   (destination/('v'+info['version'])/'install.py').write_text('changed')
   with self.assertRaisesRegex(ValueError,'Never replace'):mirror_release.mirror(destination,static,info['version'])
 def test_failed_mirror_verification_keeps_existing_distribution(self):
  info=build_release.build(self.root);folder=self.root/'dist';(folder/(info['filename']+'.sigstore.json')).write_text('{}');files={p.name:p.read_bytes() for p in folder.iterdir()}
  destination=self.root/'mirror';destination.mkdir();(destination/'latest.json').write_bytes(b'old release');static=self.root/'static';static.mkdir();(static/'install.py').write_bytes(b'old installer')
  def download(url,limit,path=None,*args,**kwargs):
   raw=files[url.rsplit('/',1)[1]]
   if path:path.write_bytes(raw)
   return raw
  with patch.object(mirror_release.release_io,'download',side_effect=download),patch.object(publish_release.release_verify,'verify',side_effect=ValueError('untrusted publisher')):
   with self.assertRaises(ValueError):mirror_release.mirror(destination,static,info['version'])
  self.assertEqual((destination/'latest.json').read_bytes(),b'old release');self.assertEqual((static/'install.py').read_bytes(),b'old installer');self.assertFalse((destination/('v'+info['version'])).exists())
if __name__=='__main__':unittest.main()

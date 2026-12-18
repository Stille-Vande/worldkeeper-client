"""Bootstrap integrity and extraction checks using owned archives; no Docker changes."""
import hashlib,importlib.util,io,json,sys,tarfile,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

SOURCE=Path(__file__).resolve().parents[1]/'install.py'
spec=importlib.util.spec_from_file_location('python_bootstrap',SOURCE);bootstrap=importlib.util.module_from_spec(spec);spec.loader.exec_module(bootstrap)

def package(entries):
 out=io.BytesIO()
 with tarfile.open(fileobj=out,mode='w:gz') as tar:
  for name,body,kind in entries:
   info=tarfile.TarInfo(name);info.type=kind
   if kind in (tarfile.SYMTYPE,tarfile.LNKTYPE):info.linkname='/etc/passwd';tar.addfile(info)
   else:info.size=len(body);tar.addfile(info,io.BytesIO(body))
 return out.getvalue()

class Bootstrap(unittest.TestCase):
 def run_main(self,archive,args,**kwargs):
  manifest={'filename':'worldkeeper-client-0.7.2.tar.gz','sha256':hashlib.sha256(archive).hexdigest(),'bytes':len(archive)};manifest.update(kwargs)
  with patch.object(bootstrap,'fetch',side_effect=[json.dumps(manifest).encode(),archive]),patch.object(bootstrap.os,'geteuid',return_value=0),patch.object(bootstrap.shutil,'which',return_value='/usr/bin/docker'):
   return bootstrap.main(args)
 def test_verified_installer_forwards_options_literally_and_cleans_temporary_files(self):
  source=b'import json,sys\nfrom pathlib import Path\nPath(sys.argv[2]).write_text(json.dumps(sys.argv))\n'
  raw=package([('worldkeeper-client/install.py',source,tarfile.REGTYPE)])
  with tempfile.TemporaryDirectory() as tmp:
   marker=Path(tmp)/'space $(must-not-execute) file';self.run_main(raw,['--prefix',str(marker),'--listen','192.168.1.5','--hostname','fixture.invalid','--port','5121'])
   argv=json.loads(marker.read_text());self.assertEqual(argv[1:],['--prefix',str(marker),'--listen','192.168.1.5','--hostname','fixture.invalid','--port','5121']);self.assertFalse(Path(argv[0]).exists())
 def test_bad_checksums_cannot_execute_package(self):
  raw=package([('worldkeeper-client/install.py',b'pass',tarfile.REGTYPE)])
  with patch.object(bootstrap.subprocess,'run') as run,self.assertRaisesRegex(RuntimeError,'checksum'):self.run_main(raw,[],sha256='0'*64)
  run.assert_not_called()
 def test_traversal_links_duplicate_paths_and_wrong_roots_are_rejected(self):
  good=('worldkeeper-client/install.py',b'pass',tarfile.REGTYPE)
  for bad in (('../escape',b'x',tarfile.REGTYPE),('/absolute',b'x',tarfile.REGTYPE),('other/install.py',b'x',tarfile.REGTYPE),('worldkeeper-client/./alias',b'x',tarfile.REGTYPE),('worldkeeper-client/link',b'',tarfile.SYMTYPE),('worldkeeper-client/hard',b'',tarfile.LNKTYPE),good):
   with self.subTest(path=bad[0]),patch.object(bootstrap.subprocess,'run') as run,self.assertRaises((RuntimeError,FileExistsError)):self.run_main(package([good,bad]),[])
   run.assert_not_called()
 def test_size_limit_and_missing_installer_are_rejected(self):
  good=package([('worldkeeper-client/install.py',b'large',tarfile.REGTYPE)])
  with patch.object(bootstrap,'MAX_EXTRACTED',4),self.assertRaisesRegex(RuntimeError,'limits'):self.run_main(good,[])
  with self.assertRaisesRegex(RuntimeError,'incomplete'):self.run_main(package([('worldkeeper-client/readme',b'no installer',tarfile.REGTYPE)]),[])
 def test_bad_manifest_types_or_filenames_are_rejected(self):
  base={'filename':'worldkeeper-client-0.7.2.tar.gz','sha256':'a'*64,'bytes':10}
  for extra in ({'filename':'../evil.py'},{'filename':None},{'bytes':True},{'bytes':0},{'bytes':bootstrap.MAX_RELEASE+1},{'sha256':None}):
   with self.assertRaises(RuntimeError):bootstrap.release_info(json.dumps(base|extra))
 def test_nonroot_and_missing_docker_fail_before_network(self):
  with patch.object(bootstrap.os,'geteuid',return_value=1000),patch.object(bootstrap,'fetch') as fetch,self.assertRaisesRegex(RuntimeError,'sudo'):bootstrap.main([])
  fetch.assert_not_called()
  with patch.object(bootstrap.os,'geteuid',return_value=0),patch.object(bootstrap.shutil,'which',return_value=None),patch.object(bootstrap,'fetch') as fetch,self.assertRaisesRegex(RuntimeError,'Docker'):bootstrap.main([])
  fetch.assert_not_called()
 def test_help_is_available_without_download_or_root(self):
  with patch.object(bootstrap,'fetch') as fetch,patch.object(bootstrap.os,'geteuid',return_value=1000),self.assertRaises(SystemExit) as error:bootstrap.main(['--help'])
  self.assertEqual(error.exception.code,0);fetch.assert_not_called()
 def test_redirects_are_rejected(self):
  with self.assertRaisesRegex(RuntimeError,'redirect'):bootstrap.NoRedirect().redirect_request(None,None,None,None,None,None)

if __name__=='__main__':unittest.main()

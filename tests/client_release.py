"""Synthetic release fixtures; no network, privilege elevation or game assets."""
import gzip,hashlib,importlib.util,io,json,os,shutil,stat,tarfile,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from worldkeeper import release_io as rio,release_verify as verify,provenance

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('test_bootstrap',ROOT/'client/bootstrap.py')
bootstrap=importlib.util.module_from_spec(spec);spec.loader.exec_module(bootstrap)
COMMIT='a'*40

def metadata(raw=b'archive',version='0.9.0'):
 return {'version':version,'filename':'worldkeeper-client-'+version+'.tar.gz','sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'platform':'linux-x86_64','repository':rio.REPOSITORY,'commit':COMMIT}

def package(path,entries):
 with tarfile.open(path,'w:gz') as tar:
  for name,raw,kind in entries:
   member=tarfile.TarInfo(name);member.type=kind;member.size=len(raw) if kind==tarfile.REGTYPE else 0
   if kind in (tarfile.SYMTYPE,tarfile.LNKTYPE):member.linkname='/outside'
   tar.addfile(member,io.BytesIO(raw))

def payload(path):
 files={name:b'# synthetic fixture\n' for name in rio.REQUIRED}
 files['install.py']=b"VERSION='0.9.0'\nraise RuntimeError('must not execute during verification')\n"
 files['worldkeeper/agent.py']=b"VERSION='0.9.0'\n"
 files['release-source.json']=json.dumps({'repository':rio.REPOSITORY,'commit':COMMIT,'version':'0.9.0'}).encode()
 package(path,[('worldkeeper-client/'+name,data,tarfile.REGTYPE) for name,data in files.items()])
 return metadata(path.read_bytes())

class ReleaseFiles(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
 def tearDown(self):self.temp.cleanup()
 def test_complete_payload_checked_without_execution(self):
  archive=self.root/'release.gz';info=payload(archive);source=rio.extract(archive,self.root/'out');rio.validate_payload(source,info)
  for name in ('install.py','worldkeeper/static/client.js','release-source.json'):
   path=source/name;original=path.read_bytes();path.unlink()
   with self.assertRaises((ValueError,OSError)):rio.validate_payload(source,info)
   path.write_bytes(original)
  with self.assertRaises(ValueError):rio.validate_payload(source,info|{'commit':'b'*40})
 def test_rejects_links_special_paths_duplicates_and_conflicts(self):
  regular=('worldkeeper-client/install.py',b'x',tarfile.REGTYPE)
  cases=[[(name,b'x',tarfile.REGTYPE)] for name in ('worldkeeper-client//x','worldkeeper-client/./x','worldkeeper-client/../x','/worldkeeper-client/x','worldkeeper-client/a\\b','worldkeeper-client/a\nx','elsewhere/x')]
  cases += [[('worldkeeper-client/bad',b'',kind)] for kind in (tarfile.SYMTYPE,tarfile.LNKTYPE,tarfile.FIFOTYPE,tarfile.CHRTYPE,tarfile.BLKTYPE)]
  cases += [[regular,regular],[('worldkeeper-client/parent',b'x',tarfile.REGTYPE),('worldkeeper-client/parent/file',b'x',tarfile.REGTYPE)], [('worldkeeper-client/parent/file',b'x',tarfile.REGTYPE),('worldkeeper-client/parent',b'x',tarfile.REGTYPE)]]
  for index,entries in enumerate(cases):
   with self.subTest(index=index):
    archive=self.root/str(index);package(archive,entries)
    with self.assertRaises(ValueError):rio.extract(archive,self.root/('out'+str(index)))
  self.assertFalse((self.root/'x').exists())
 def test_preexisting_symlink_target_rejected(self):
  archive=self.root/'release';payload(archive);(self.root/'out').symlink_to(self.root,target_is_directory=True)
  with self.assertRaises(ValueError):rio.extract(archive,self.root/'out')
 def test_both_payload_and_entire_gzip_stream_are_bounded(self):
  archive=self.root/'release';payload(archive)
  with patch.object(rio,'MAX_EXPANDED',1),self.assertRaises(ValueError):rio.extract(archive,self.root/'out')
  with gzip.open(archive,'wb') as out:out.write(bytes(5*1024**2))
  with patch.object(rio,'MAX_EXPANDED',1),self.assertRaises(ValueError):rio.extract(archive,self.root/'padding')
 def test_malformed_and_truncated_archive_rejected(self):
  archive=self.root/'release';payload(archive);archive.write_bytes(archive.read_bytes()[:40])
  with self.assertRaises((ValueError,OSError,EOFError,tarfile.TarError)):rio.extract(archive,self.root/'out')
 def test_manifest_validation_and_version_pinning(self):
  for field,value in (('bytes',True),('bytes',rio.MAX_ARCHIVE+1),('bytes',0),('filename','../bad'),('sha256','A'*64),('commit','main'),('repository','https://github.com/other/repo'),('version','1.2.3;id'),('platform','other')):
   with self.subTest(field=field),self.assertRaises(ValueError):rio.metadata(metadata()|{field:value})
  with patch.object(rio,'download',return_value=json.dumps(metadata()).encode()) as download:
   with self.assertRaises(ValueError):bootstrap.acquire(self.root,'0.8.4')
   self.assertEqual(download.call_count,1);self.assertIn('/v0.8.4/',download.call_args.args[0])
 def test_untrusted_metadata_rejected_before_download(self):
  info=metadata();info.pop('commit');info.pop('repository')
  with patch.object(rio,'download',return_value=json.dumps(info).encode()) as download:
   with self.assertRaises(ValueError):bootstrap.acquire(self.root)
   self.assertEqual(download.call_count,1)
 def test_bounded_download_and_interruption(self):
  class Response(io.BytesIO):status=200
  with patch.object(rio,'open_url',return_value=Response(b'oversize')):
   with self.assertRaises(ValueError):rio.download(rio.LATEST,3)
  with patch.object(rio,'open_url',side_effect=OSError('interrupted')):
   with self.assertRaisesRegex(ValueError,'interrupted'):rio.download(rio.LATEST,10)
 def test_safe_handoff_rejects_links_and_oversize(self):
  original=self.root/'file';original.write_bytes(b'fixture');linked=self.root/'link';linked.symlink_to(original)
  with self.assertRaises(OSError):bootstrap.copy_regular(linked,self.root/'bad',10)
  with self.assertRaises(ValueError):bootstrap.copy_regular(original,self.root/'big',2)
  bootstrap.copy_regular(original,self.root/'copy',10);self.assertEqual((self.root/'copy').read_bytes(),b'fixture');self.assertEqual(stat.S_IMODE((self.root/'copy').stat().st_mode),0o600)
 def test_verify_only_never_elevates_or_executes_and_cleans_up(self):
  archive=self.root/'fixture';info=payload(archive);stages=[]
  def acquire(work,selected):
   stages.append(work);self.assertEqual(selected,'0.9.0');self.assertEqual(stat.S_IMODE(work.stat().st_mode),0o700)
   shutil.copyfile(archive,work/info['filename']);(work/'attestation.json').write_text('{}');return info
  with patch.object(bootstrap,'acquire',side_effect=acquire),patch.object(verify,'verify',return_value={'status':'VERIFIED'}),patch.object(bootstrap.subprocess,'call') as execute:
   self.assertEqual(bootstrap.main(['--version','0.9.0','--verify-only']),0);execute.assert_not_called()
  self.assertTrue(stages);self.assertFalse(stages[0].exists())
 def test_failed_verification_cleans_up_before_elevation(self):
  archive=self.root/'fixture';info=payload(archive);stages=[]
  def acquire(work,selected):stages.append(work);shutil.copyfile(archive,work/info['filename']);return info
  with patch.object(bootstrap,'acquire',side_effect=acquire),patch.object(verify,'verify',side_effect=ValueError('invalid provenance')),patch.object(bootstrap.subprocess,'call') as execute:
   with self.assertRaises(ValueError):bootstrap.main([])
   execute.assert_not_called()
  self.assertFalse(stages[0].exists())
 def test_handoff_copies_then_rechecks_new_root_stage(self):
  source=self.root/'source';source.mkdir();target=self.root/'target';target.mkdir();info=metadata()
  (source/'release.json').write_text(json.dumps(info));(source/info['filename']).write_bytes(b'archive');(source/'attestation.json').write_bytes(b'{}');(source/verify.CLI_ARCHIVE).write_bytes(b'cli fixture')
  self.assertEqual(bootstrap.receive(target,source,'0.9.0')['sha256'],info['sha256'])
  (source/info['filename']).write_bytes(b'changed')
  self.assertEqual((target/info['filename']).read_bytes(),b'archive')

class AttestationPolicy(ReleaseFiles):
 def test_policy_uses_exact_workflow_commit_ids_and_no_credentials(self):
  archive=self.root/'release';archive.write_bytes(b'archive');bundle=self.root/'bundle';bundle.write_text('{}');info=metadata()
  result=[{'verificationResult':{'signature':{'certificate':{'sourceRepositoryIdentifier':verify.REPOSITORY_ID,'sourceRepositoryOwnerIdentifier':verify.OWNER_ID}},'statement':{'predicateType':'https://slsa.dev/provenance/v1'}}}]
  def run(args,**kwargs):
   self.assertIn('--deny-self-hosted-runners',args);self.assertEqual(args[args.index('--cert-identity')+1],verify.IDENTITY)
   self.assertEqual(args[args.index('--source-digest')+1],COMMIT);self.assertEqual(args[args.index('--source-ref')+1],'refs/heads/main')
   self.assertNotIn('GH_TOKEN',kwargs['env']);self.assertNotIn('HTTPS_PROXY',kwargs['env']);kwargs['stdout'].write(json.dumps(result).encode());return SimpleNamespace(returncode=0)
  with patch.object(verify,'verifier',return_value=self.root/'gh'),patch.object(verify.subprocess,'run',side_effect=run):
   self.assertEqual(verify.verify(archive,info,bundle,self.root)['status'],'VERIFIED')
   result[0]['verificationResult']['signature']['certificate']['sourceRepositoryIdentifier']='999'
   with self.assertRaisesRegex(ValueError,'publisher'):verify.verify(archive,info,bundle,self.root)
 def test_cli_rejection_is_never_marked_verified(self):
  archive=self.root/'release';archive.write_bytes(b'archive');bundle=self.root/'bundle';bundle.write_text('{}')
  with patch.object(verify,'verifier',return_value=self.root/'gh'),patch.object(verify.subprocess,'run',return_value=SimpleNamespace(returncode=1)):
   with self.assertRaisesRegex(ValueError,'authenticity'):verify.verify(archive,metadata(),bundle,self.root)
 def test_tampered_release_rejected_before_verifier_execution(self):
  archive=self.root/'release';archive.write_bytes(b'tampered');bundle=self.root/'bundle';bundle.write_text('{}')
  with patch.object(verify,'verifier') as verifier:
   with self.assertRaises(ValueError):verify.verify(archive,metadata(),bundle,self.root)
   verifier.assert_not_called()
 def test_legacy_and_local_source_are_not_automatically_verified(self):
  self.assertEqual(provenance.inspect(self.root/'absent')['status'],'UNKNOWN')
  value=provenance.prepare(self.root,'0.9.0');self.assertEqual(value['status'],'UNVERIFIED')
  provenance.commit(self.root,value);visible=provenance.inspect(self.root/'provenance/installation.json')
  self.assertEqual(visible['status'],'UNVERIFIED');self.assertEqual(visible['runtime_integrity'],'UNKNOWN')
  path=self.root/'provenance/installation.json';v=json.loads(path.read_text());v['password']='not returned';path.write_text(json.dumps(v));self.assertNotIn('password',provenance.inspect(path))
  v['status']='ASSUMED_SAFE';path.write_text(json.dumps(v));self.assertEqual(provenance.inspect(path)['status'],'UNKNOWN')
 def test_unprivileged_or_exposed_evidence_is_rejected(self):
  folder=self.root/'evidence';folder.mkdir(mode=0o755)
  with self.assertRaises(ValueError):provenance.private_evidence(folder)
 def test_provenance_summary_readable_after_private_updater_umask(self):
  old=os.umask(0o077)
  try:
   provenance.commit(self.root,provenance.prepare(self.root,'0.9.0'))
   folder=self.root/'provenance';private=folder/'retained-private-evidence';private.mkdir(mode=0o700)
   folder.chmod(0o700)
   provenance.commit(self.root,provenance.prepare(self.root,'0.9.0'))
  finally:os.umask(old)
  self.assertEqual(folder.stat().st_mode&0o777,0o755)
  self.assertEqual((folder/'installation.json').stat().st_mode&0o777,0o644)
  self.assertEqual(private.stat().st_mode&0o777,0o700)
 def test_unreadable_provenance_does_not_break_update_checks(self):
  with patch.object(Path,'exists',side_effect=PermissionError('private parent')):
   value=provenance.inspect(self.root/'installation.json')
  self.assertEqual(value['status'],'UNKNOWN')
  self.assertIn('could not be read',value['message'])
 def test_malformed_provenance_is_unknown(self):
  path=self.root/'installation.json'
  for value in ([],None,'invalid'):
   path.write_text(json.dumps(value))
   self.assertEqual(provenance.inspect(path)['status'],'UNKNOWN')

if __name__=='__main__':unittest.main()

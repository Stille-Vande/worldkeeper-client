#!/usr/bin/env python3
"""Optional Docker smoke test. Only disposable owned fixtures; no modules or live games.

Build client/runtime first, then run:
  python3 tests/nwnx_runtime_smoke.py --image worldkeeper-plugins-runtime:20261221
The SDK is used only to compile the synthetic .NET fixture, never in the client.
"""
import argparse,json,os,shutil,subprocess,tempfile,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SDK='mcr.microsoft.com/dotnet/sdk:10.0-noble@sha256:75e4e163eab3277548a21815b44d3ac4aef3ecfd86150ab7543ba9074555dc2e'

def run(args,timeout=300):
 name='worldkeeper-nwnx-test-'+uuid.uuid4().hex[:12];args=args[:2]+['--name',name]+args[2:]
 try:return subprocess.check_output(args,stderr=subprocess.STDOUT,timeout=timeout,text=True)
 finally:subprocess.run(['docker','rm','-f',name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--image',required=True);args=parser.parse_args()
 common=['docker','run','--rm','--network','none','--cap-drop','ALL','--security-opt','no-new-privileges']
 catalog=json.loads((ROOT/'client/worldkeeper/plugins_catalog.json').read_text())
 expected={r['name'] for r in catalog['plugins']}|set(catalog['support_libraries'])
 inventory=run(common+['--read-only','--entrypoint','/bin/sh',args.image,'-c','ls /nwn/nwnx/NWNX_*.so'])
 actual={Path(line).name.removeprefix('NWNX_').removesuffix('.so') for line in inventory.splitlines()}
 assert actual==expected,(actual-expected,expected-actual)
 deps=run(common+['--read-only','--entrypoint','/bin/sh',args.image,'-c','export LD_LIBRARY_PATH=/nwn/nwnx; for f in /nwn/nwnx/*.so; do ldd "$f"; done'])
 assert 'not found' not in deps
 with tempfile.TemporaryDirectory(prefix='worldkeeper-nwnx-fixture-') as temp:
  work=Path(temp);work.chmod(0o755)
  for p in (ROOT/'tests/fixtures/nwnx').iterdir():shutil.copy2(p,work/p.name)
  run(common+['--user',str(os.getuid())+':'+str(os.getgid()),'--tmpfs','/tmp:rw,exec,nosuid,size=1g','-e','HOME=/tmp','-e','DOTNET_CLI_TELEMETRY_OPTOUT=1','--mount','type=bind,source='+str(work)+',target=/source','--workdir','/source',SDK,'dotnet','build','-o','/source/output'])
  command=common+['--read-only','--memory','1g','--pids-limit','128','--tmpfs','/tmp:rw,noexec,nosuid,uid=1000,gid=1000,size=128m','--tmpfs','/nwn/home:rw,nosuid,uid=1000,gid=1000,size=64m','--mount','type=bind,source='+str(work)+',target=/fixture,readonly','--entrypoint','/nwn/data/bin/linux-amd64/nwserver']
  env={'LD_PRELOAD':'/nwn/nwnx/NWNX_Core.so','NWNX_CORE_LOAD_PATH':'/nwn/nwnx','NWNX_CORE_LOG_LEVEL':'6','NWNX_CORE_SKIP_ALL':'y','NWNX_RUBY_SKIP':'n','NWNX_RUBY_PRELOAD_SCRIPT':'/fixture/owned','NWNX_DOTNET_NEW_BOOTSTRAP':'true','NWNX_DOTNET_SKIP':'n','NWNX_DOTNET_ASSEMBLY':'/fixture/output/Owned'}
  for k,v in env.items():command+=['-e',k+'='+v]
  # Intentionally absent: tests plugin initialization, NOT module/gameplay validity.
  command += [args.image,'-userdirectory','/nwn/home','-module','OwnedMissing','-publicserver','0']
  try:output=run(command,timeout=60)
  except subprocess.CalledProcessError as error:output=error.output
  assert 'WORLDKEEPER_DOTNET_FIXTURE_OK' in output,output
  assert 'WORLDKEEPER_RUBY_FIXTURE_OK' in output,output
  assert 'Encountered error' not in output and 'Unable to load hostfxr' not in output,output
  print(json.dumps({'libraries':len(actual),'missing_linked_libraries':False,'ruby_embedded_standard_library':True,'dotnet_bootstrap':True,'network':'none','community_assets_used':False}))
if __name__=='__main__':main()

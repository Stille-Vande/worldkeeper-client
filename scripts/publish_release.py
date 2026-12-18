#!/usr/bin/env python3
"""Maintainer release request on main; no PR trigger or arbitrary package URL."""
import hashlib,json,os,re,subprocess,time,urllib.request
from pathlib import Path

def command(*args):return subprocess.check_output(args,text=True).strip()
def api(path):return json.loads(command('gh','api',path))
def main():
    request=json.loads(Path('.github/release.json').read_text())
    assert set(request)=={'version','commit','prerelease'}
    version,commit=request['version'],request['commit']
    assert re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',version)
    assert re.fullmatch(r'[0-9a-f]{40}',commit) and type(request['prerelease']) is bool
    repo=os.environ['GH_REPO'];assert repo=='Stille-Vande/worldkeeper-client'
    # A maintainer records the exact source commit. Passing PR checks are insufficient.
    for _ in range(90):
        runs=api(f'repos/{repo}/actions/runs?head_sha={commit}&event=push')['workflow_runs']
        checks=[r for r in runs if r['name']=='Client checks' and r['head_branch']=='main' and r['head_repository']['full_name']==repo]
        if checks:
            latest=max(checks,key=lambda r:r['id'])
            if latest['status']=='completed':
                assert latest['conclusion']=='success','Client checks must pass';break
        time.sleep(10)
    else:raise RuntimeError('Timed out waiting for successful main-branch checks')
    command('git','fetch','--depth=1','origin',commit)
    command('git','checkout','--detach',commit)
    command('python','scripts/build_release.py')
    info=json.loads(Path('dist/release.json').read_text());assert info['version']==version
    files=[Path('dist')/info['filename'],Path('dist/release.json'),Path('dist/SHA256SUMS')]
    assert hashlib.sha256(files[0].read_bytes()).hexdigest()==info['sha256']
    tag='v'+version
    releases=api(f'repos/{repo}/releases?per_page=100')
    existing=next((r for r in releases if r['tag_name']==tag),None)
    if existing:
        assert existing['target_commitish']==commit,'Never replace a release with different source'
        assets={a['name']:a for a in existing['assets']}
        for file in files:
            asset=assets[file.name]
            with urllib.request.urlopen(asset['browser_download_url'],timeout=60) as response:data=response.read(file.stat().st_size+1)
            assert data==file.read_bytes(),'Never replace published release bytes'
        command('gh','release','edit',tag,'--prerelease='+str(request['prerelease']).lower())
        if not request['prerelease']:command('gh','release','edit',tag,'--latest')
    else:
        notes=Path('/tmp/worldkeeper-release-notes.md')
        notes.write_text('Install from a Git checkout with `sudo python3 install.py`. Use **Client & updates** for subsequent published releases; use `uninstall.py` for export and removal.\n\n'+ '\n'.join('- '+n for n in info['notes'])+'\n\nCommunity modules and saves are not included in this source package. See the repository documentation for helper privileges and recovery limits.\n')
        args=['gh','release','create',tag,*map(str,files),'--target',commit,'--title','Worldkeeper '+version,'--notes-file',str(notes)]
        if request['prerelease']:args+=['--prerelease']
        else:args+=['--latest']
        command(*args)
    if version=='0.8.1' and not request['prerelease']:
        # The initial preview is retained immutably, with a clear migration notice.
        preview=next((r for r in releases if r['tag_name']=='v0.8.0' and r['prerelease']),None)
        if preview:
            note=Path('/tmp/worldkeeper-preview-notice.md')
            warning='**Superseded preview: use 0.8.1 or newer.** If you installed 0.8.0, clone the current repository and run `sudo python3 install.py` once before using UI updates. This preview had update packaging and recovery permission defects; its files are retained for release history.\n\n'
            original=preview.get('body') or ''
            note.write_text(warning+original if not original.startswith('**Superseded preview:') else original)
            command('gh','release','edit','v0.8.0','--title','Worldkeeper 0.8.0 — superseded preview','--notes-file',str(note))
    print('Published '+tag+(' as a pre-release' if request['prerelease'] else ' as the latest release'))
if __name__=='__main__':main()

"""Generate standalone bootstraps from the same sources used by UI updates."""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
LOADER='''import sys, types
package=types.ModuleType('worldkeeper')
package.__path__=[]
sys.modules['worldkeeper']=package
for name,source in SOURCES.items():
    module=types.ModuleType(name)
    sys.modules[name]=module
    if name.startswith('worldkeeper.'):
        setattr(package,name.rsplit('.',1)[1],module)
    exec(compile(source,'<Worldkeeper '+name+'>','exec'),module.__dict__)
bootstrap=sys.modules['worldkeeper_bootstrap']
bootstrap.FROZEN_SOURCE='SOURCES='+repr(SOURCES)+'\\nLOADER='+repr(LOADER)+'\\nexec(LOADER)\\n'
raise SystemExit(bootstrap.entry())
'''

def program():
    sources={name:(ROOT/path).read_text() for name,path in (
        ('worldkeeper.release_io','client/worldkeeper/release_io.py'),
        ('worldkeeper.release_verify','client/worldkeeper/release_verify.py'),
        ('worldkeeper_bootstrap','client/bootstrap.py'))}
    return '#!/usr/bin/env python3\n# Generated from the versioned Worldkeeper bootstrap sources.\nSOURCES='+repr(sources)+'\nLOADER='+repr(LOADER)+'\nexec(LOADER)\n'

if __name__=='__main__':
    import sys
    sys.stdout.write(program())

"""Per-world selections over the pinned official NWNX bundle; no arbitrary env input."""
import copy,json,re
from pathlib import Path
from .common import require,checksum,safe
from .settings import stopped,home

CATALOG=json.loads(Path(__file__).with_name('plugins_catalog.json').read_text())
NAMES={row['name'] for row in CATALOG['plugins']}

def validate(w):
 require(type(w.get('dotnet_new_bootstrap',True)) is bool,'Invalid .NET bootstrap setting.')
 overrides=w.get('plugin_overrides',{})
 require(isinstance(overrides,dict) and set(overrides)<=NAMES and all(type(v) is bool for v in overrides.values()),'Invalid NWNX plugin selection.')
 assembly=w.get('dotnet_assembly','')
 require(isinstance(assembly,str) and len(assembly)<=200 and (not assembly or re.fullmatch(r'[A-Za-z0-9_-]+(?:/[A-Za-z0-9_.-]+)*',assembly) and all(p not in ('.','..') for p in assembly.split('/')) and not assembly.lower().endswith('.dll')),'Use a relative .NET assembly path without the .dll extension.')

def defaults(agent,w):
 profile=agent.profiles.get(w.get('runtime_profile'),{});required={n.casefold() for n in w.get('plugins',[])}
 result={n:n.casefold() in required or str(profile.get('NWNX_'+n.upper()+'_SKIP','y')).lower() in ('n','0','false') for n in NAMES}
 # Historical launcher default, retained for existing worlds.
 result['ServerLogRedirector']=True
 if w['database']=='mariadb':result['SQL']=True
 return result

def selected(agent,w):
 validate(w);result=defaults(agent,w);result.update(w.get('plugin_overrides',{}))
 if w['database']=='mariadb':result['SQL']=True
 return result

def revision(agent,w):
 return checksum({'defaults':defaults(agent,w),'overrides':w.get('plugin_overrides',{}),'enabled':w['config'].get('nwnx_enabled',True),'assembly':w.get('dotnet_assembly',''),'dotnet_new_bootstrap':w.get('dotnet_new_bootstrap',True),'revision':w.get('plugins_revision',0)})

def listing(agent,w):
 states=selected(agent,w);base=defaults(agent,w);required={n.casefold() for n in w.get('plugins',[])}
 return {'revision':revision(agent,w),'enabled':w['config'].get('nwnx_enabled',True),'running':bool((agent.engine(w) or {}).get('State',{}).get('Running')),
  'database_required':w['database']=='mariadb','dotnet_new_bootstrap':w.get('dotnet_new_bootstrap',True),'dotnet_assembly':w.get('dotnet_assembly',''),'source_commit':CATALOG['source_commit'],'engine':CATALOG['engine'],
  'plugins':[row|{'enabled':states[row['name']],'default':base[row['name']],'required':row['name'].casefold() in required,'locked':row['name']=='SQL' and w['database']=='mariadb'} for row in CATALOG['plugins']],
  'unknown':[n for n in w.get('plugins',[]) if n.casefold() not in {k.casefold() for k in NAMES|{'Core','SWIG_DotNET'}}]}

def change(agent,w,data):
 stopped(agent,w);require(data.get('confirm') is True,'Confirm the NWNX changes.')
 require(data.get('revision')==revision(agent,w),'NWNX settings changed. Refresh before saving.',409)
 require(set(data)<={'id','revision','confirm','enabled','plugins','reset','dotnet_assembly','dotnet_new_bootstrap'},'Unknown NWNX setting.')
 candidate=copy.deepcopy(w)
 if data.get('reset') is True:
  candidate.pop('plugin_overrides',None);candidate.pop('dotnet_assembly',None);candidate.pop('dotnet_new_bootstrap',None)
  candidate['config']['nwnx_enabled']=w.get('baseline',{}).get('nwnx_enabled',True)
 else:
  changes=data.get('plugins',{});enabled=data.get('enabled',w['config'].get('nwnx_enabled',True))
  require(type(enabled) is bool,'NWNX must be on or off.')
  candidate['plugin_overrides']=dict(w.get('plugin_overrides',{}))
  require(isinstance(changes,dict),'Invalid NWNX plugin selection.')
  candidate['plugin_overrides'].update(changes);candidate['config']['nwnx_enabled']=enabled
  for key in ('dotnet_assembly','dotnet_new_bootstrap'):
   if key in data:candidate[key]=data[key]
 validate(candidate)
 require(w['database']!='mariadb' or candidate['config']['nwnx_enabled'] and candidate.get('plugin_overrides',{}).get('SQL',True),'This world needs NWNX SQL for its MariaDB connection.',409)
 base=defaults(agent,w);candidate['plugin_overrides']={k:v for k,v in candidate.get('plugin_overrides',{}).items() if v!=base[k]}
 before=selected(agent,w);after=selected(agent,candidate)
 changes=[k+(' enabled' if after[k] else ' disabled') for k in sorted(NAMES) if before[k]!=after[k]]
 if w['config'].get('nwnx_enabled',True)!=candidate['config']['nwnx_enabled']:changes.append('NWNX '+('enabled' if candidate['config']['nwnx_enabled'] else 'disabled'))
 if w.get('dotnet_assembly','')!=candidate.get('dotnet_assembly',''):changes.append('.NET assembly changed')
 if w.get('dotnet_new_bootstrap',True)!=candidate.get('dotnet_new_bootstrap',True):changes.append('.NET bootstrap changed')
 candidate['plugins_revision']=w.get('plugins_revision',0)+1;agent.write(candidate)
 agent.audit(w,'NWNX settings saved',', '.join(changes) or 'Template selections restored.')
 return {'ok':True,'message':'NWNX settings saved for the next Start.'}

def environment(agent,w,env):
 states=selected(agent,w)
 require(w['database']!='mariadb' or w['config'].get('nwnx_enabled',True),'This world needs NWNX for its MariaDB connection.',409)
 for name,enabled in states.items():env['NWNX_'+name.upper()+'_SKIP']='n' if enabled else 'y'
 # This is a support library for managed code, not a loadable NWNX plugin.
 env['NWNX_SWIG_DOTNET_SKIP']='y'
 env['NWNX_CORE_LOAD_EXPERIMENTAL_PLUGIN']='y' if states['Experimental'] else 'n'
 if states['DotNET'] and w['config'].get('nwnx_enabled',True):
  assembly=w.get('dotnet_assembly','')
  require(assembly,'Set the .NET assembly path in NWNX settings before starting.',409)
  for suffix in ('.dll','.runtimeconfig.json'):
   path=safe(home(agent,w),assembly+suffix);require(path.is_file(),'The .NET assembly or runtime configuration is missing from this world.',409)
  env['NWNX_DOTNET_NEW_BOOTSTRAP']='true' if w.get('dotnet_new_bootstrap',True) else 'false'
  env['NWNX_DOTNET_ASSEMBLY']='/nwn/home/'+assembly

"""Owner-supplied local modules. Bounded data import; never execute archive installers."""
import contextvars,copy,hashlib,io,json,os,re,secrets,shutil,stat,struct,threading,time,zipfile
from pathlib import Path,PurePosixPath
from .common import json_paths,remove_json,json_exists,json_mtime,purge_json,Fault,require,safe,read_json,atomic_json,checksum
from . import settings
from .module_formats import module_dependencies,erf_entries
CHUNK=4*1024**2
MAX_FILE=16*1024**3
MAX_TOTAL=64*1024**3
MAX_FILES=10000
GAME_EXT=set('2da ncs nss mdl mdx walk pwk dwk wok set itp utc uti utp utd ute utm utw utt uts utg dlg jrl bic are git gic ifo fac plt tga dds txi mtr gui ini ltr dwk pheno wav bmu mp3 ogg wbm bik png jpg jpeg'.split())
ROOT_EXT={'modules':{'mod'},'hak':{'hak'},'tlk':{'tlk'},'music':{'bmu','mp3','ogg','wav'},'sounds':{'wav','ogg'},'ambient':{'wav','ogg'},'portraits':{'tga','dds','png','jpg','jpeg'},'movies':{'bik','wbm'},'database':{'sqlite3','sqlite','db','ndb'},'override':GAME_EXT,'development':GAME_EXT}
CLIENT_ROOTS={'hak','tlk','music','sounds','ambient','portraits','movies','override'}
REFERENCE_EXT={'txt','md','pdf','rtf','html','json','yaml','yml','xml','sql'}
UPLOAD_EXT={'zip','mod','hak','tlk','tml'}|set.union(*ROOT_EXT.values())|REFERENCE_EXT
DEFAULT_ROOT={'mod':'modules','hak':'hak','tlk':'tlk','bmu':'music','sqlite3':'database','sqlite':'database','db':'database','ndb':'database'}

def ident(key):require(isinstance(key,str) and re.fullmatch('[a-f0-9]{32}',key),'Invalid local module identifier.');return key
def folder(agent,key):return safe(agent.root,'local-modules/'+ident(key))
def read(agent,key):
 row=read_json(safe(folder(agent,key),'record.json'));require(row,'Local module not found.',404);return row
def write(agent,row):atomic_json(safe(folder(agent,row['id']),'record.json'),row)
def summary(row):return {k:row.get(k) for k in ('id','title','state','message','created_at','updated_at','favorite','file_count','bytes','module','database','job_file','job_files')}
def listing(agent):
 root=safe(agent.root,'local-modules');root.mkdir(exist_ok=True)
 return {'entries':[summary(read(agent,p.parent.name)) for p in json_paths(root,'*/record.json') if re.fullmatch('[a-f0-9]{32}',p.parent.name)]}
def create(agent,data):
 title=data.get('title','My module');require(isinstance(title,str) and 1<=len(title)<=100 and all(ord(c)>=32 for c in title),'Use a title of 1–100 characters.')
 require(len(listing(agent)['entries'])<500,'Remove an unused local import before adding another.')
 row={'id':secrets.token_hex(16),'title':title,'state':'uploading','created_at':time.time(),'updated_at':time.time(),'uploads':[],'files':[],'notes':[],'favorite':False,'message':'Choose a module and its supporting files.'};folder(agent,row['id']).mkdir(mode=0o700);write(agent,row);return summary(row)
def begin_upload(agent,data):
 row=read(agent,data.get('id'));require(row['state'] in ('uploading','review','failed','interrupted'),'This import is already prepared or processing.',409)
 name=data.get('name');size=data.get('bytes');safe(Path('/local-upload'),name)
 require(type(size) is int and 0<=size<=MAX_FILE,'File exceeds the import limits.')
 if data.get('upload'):
  token=ident(data['upload']);u=next((u for u in row['uploads'] if u['id']==token),None)
  require(u and u['name']==name and u['bytes']==size,'Reselect the same source file to resume.',409)
  path=upload_path(agent,row,u);offset=path.stat().st_size
  require(0<=offset<=size,'Stored upload size is invalid.',409)
  # Recover a completed append whose acknowledgement/metadata write was interrupted.
  if offset==size and not u['complete']:u['complete']=True;write(agent,row)
  return {'upload':token,'offset':offset,'chunk_bytes':CHUNK,'complete':u['complete']}
 require(len(row['uploads'])<MAX_FILES and type(size) is int and 0<=size<=MAX_FILE,'File exceeds the import limits.')
 require(sum(u['bytes'] for u in row['uploads'])+size<=MAX_TOTAL,'This import exceeds 64 GiB.')
 require(shutil.disk_usage(agent.root).free>size+256*1024**2,'Insufficient free space for this upload.',409)
 ext=PurePosixPath(name).suffix.lower().lstrip('.');require(ext in UPLOAD_EXT,'Choose a module, ZIP package, or NWN data file. Installers and executable plugins are not accepted.')
 token=secrets.token_hex(16);path=safe(folder(agent,row['id']),'uploads/'+token);path.parent.mkdir(exist_ok=True)
 with path.open('xb') as stream:os.chmod(path,0o600)
 row['uploads'].append({'id':token,'name':name,'bytes':size,'complete':size==0});row.update(state='uploading',updated_at=time.time());write(agent,row);return {'upload':token,'offset':0,'chunk_bytes':CHUNK}
def upload_path(agent,row,u):
 cached=cache_path(agent,u['sha256']) if u.get('sha256') else None
 return cached if cached and cached.is_file() else safe(folder(agent,row['id']),'uploads/'+u['id'])
def check_upload(agent,data):
 row=read(agent,data.get('id'));require(row['state'] in ('uploading','review','failed','interrupted'),'Import is not accepting uploads.',409)
 token=ident(data.get('upload'));u=next((u for u in row['uploads'] if u['id']==token),None);require(u,'Upload not found.',404)
 offset=data.get('offset');length=data.get('bytes');digest=data.get('sha256')
 require(type(offset) is int and offset>=0 and type(length) is int and 0<length<=CHUNK and isinstance(digest,str) and re.fullmatch('[a-f0-9]{64}',digest),'Invalid upload verification.')
 path=upload_path(agent,row,u);require(offset+length<=path.stat().st_size,'Upload changed. Reselect the file to resume.',409)
 with path.open('rb') as stream:stream.seek(offset);raw=stream.read(length)
 require(len(raw)==length and hashlib.sha256(raw).hexdigest()==digest,'This file differs from the received source. Remove the unfinished upload before replacing it.',409)
 return {'offset':offset+length,'verified':True}
def upload(agent,key,token,offset,raw):
 row=read(agent,key);ident(token);require(row['state'] in ('uploading','review','failed','interrupted'),'This import is not accepting uploads.',409)
 u=next((u for u in row['uploads'] if u['id']==token),None);require(u,'Upload is unavailable.',409)
 path=upload_path(agent,row,u);require(type(offset) is int and offset>=0 and 0<len(raw)<=CHUNK and offset+len(raw)<=u['bytes'],'Invalid upload chunk.')
 received=path.stat().st_size
 if offset<received:
  require(offset+len(raw)<=received,'Upload offset changed. Reselect the file to resume.',409)
  with path.open('rb') as stream:stream.seek(offset);previous=stream.read(len(raw))
  require(previous==raw,'This file differs from the received source. Remove the unfinished upload before replacing it.',409)
  return {'offset':offset+len(raw),'complete':received==u['bytes']}
 require(row['state']=='uploading' and not u['complete'] and offset==received,'Upload offset changed. Reselect the file to resume.',409)
 require(shutil.disk_usage(agent.root).free>len(raw)+64*1024**2,'Insufficient free space.',409)
 with path.open('ab') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
 if offset+len(raw)==u['bytes']:u['complete']=True;row['updated_at']=time.time();write(agent,row)
 return {'offset':offset+len(raw),'complete':u['complete']}
def cache_path(agent,sha):
 require(isinstance(sha,str) and re.fullmatch('[a-f0-9]{64}',sha),'Invalid local file digest.');return safe(agent.root,'cache/'+sha[:2]+'/'+sha)
def cache_stream(agent,stream,length):
 require(0<=length<=MAX_FILE,'Expanded file exceeds the import limit.')
 temp=safe(agent.root,'local-modules/.extract-'+secrets.token_hex(16));sha=hashlib.sha256();md5=hashlib.md5(usedforsecurity=False);size=0
 try:
  with temp.open('xb') as out:
   os.chmod(temp,0o600)
   while block:=stream.read(1024**2):
    size+=len(block);require(size<=length,'Expanded file exceeds its declared size.');sha.update(block);md5.update(block);out.write(block)
   out.flush();os.fsync(out.fileno())
  require(size==length,'Uploaded file is incomplete.')
  info={'sha256':sha.hexdigest(),'md5':md5.hexdigest(),'bytes':size};target=cache_path(agent,info['sha256']);target.parent.mkdir(parents=True,exist_ok=True)
  if target.exists():require(agent.repo.verified(target,info),'A cached object is damaged. Repair the local cache before importing.',409)
  else:os.replace(temp,target)
  return info
 finally:temp.unlink(missing_ok=True)
def asset(agent,info):
 path=cache_path(agent,info['sha256']);require(agent.repo.verified(path,info),'A local module file is missing or changed. Import the source again.',409);return path

def destination(name):
 parts=PurePosixPath(name).parts;ext=PurePosixPath(name).suffix.lower().lstrip('.');base=parts[-1].lower()
 if any(p.lower() in ('servervault','saves') for p in parts[:-1]):return None,'reference'
 if base=='settings.tml':return None,'settings'
 if ext not in set.union(*ROOT_EXT.values()):return None,'reference'
 require(re.fullmatch('[a-z0-9][a-z0-9 _.,()+@!\u002d]{0,150}',base),'Use ordinary NWN filenames without reserved path characters.')
 found=[i for i,p in enumerate(parts[:-1]) if p.lower() in ROOT_EXT]
 root=parts[found[-1]].lower() if found else DEFAULT_ROOT.get(ext)
 if root and ext in ROOT_EXT[root]:
  # Game resources are flattened only within their explicit NWN directory.
  require(not found or len(parts)-found[-1]==2,'Nested game directories need a manual review before import.')
  return root+'/'+base,'game'
 if ext in set.union(*ROOT_EXT.values()):return None,'unplaced'
 return None,'reference'

def inspect_file(agent,info,name,index):
 target,kind=destination(name);row=info|{'id':str(index),'source':name,'destination':target,'kind':kind,'audience':'both' if target and target.split('/')[0] in CLIENT_ROOTS-{'override'} else 'server','included':target is not None or kind=='settings'}
 path=cache_path(agent,info['sha256']);ext=PurePosixPath(name).suffix.lower()
 if ext=='.mod':
  with path.open('rb') as stream:require(stream.read(8)==b'MOD V1.0','Not an NWN module archive: '+name)
  row['dependencies']=module_dependencies(path)
 elif ext=='.hak':
  with path.open('rb') as stream:require(stream.read(8)==b'HAK V1.0','Invalid HAK archive: '+name)
  erf_entries(path)
 elif ext=='.tlk':
  with path.open('rb') as stream:header=stream.read(20)
  require(len(header)==20 and header[:8]==b'TLK V3.0','Invalid talk table: '+name);count,offset=struct.unpack_from('<II',header,12);require(count<=1000000 and 20+count*40<=offset<=info['bytes'],'Invalid talk-table directory: '+name)
 return row

def zip_limits(path,max_files=MAX_FILES):
 with path.open('rb') as stream:
  size=path.stat().st_size;stream.seek(max(0,size-65557));tail=stream.read();pos=tail.rfind(b'PK\x05\x06');require(pos>=0 and pos+22<=len(tail),'Invalid ZIP directory.')
  disk,cd_disk,on_disk,count,cd_size,cd_offset,comment=struct.unpack_from('<4H2IH',tail,pos+4);require(disk==cd_disk==0 and pos+22+comment==len(tail),'Multi-volume or malformed ZIP packages are unsupported.')
  if count==65535 or cd_size==0xffffffff or cd_offset==0xffffffff:
   loc=max(0,size-65557)+pos-20;require(loc>=0,'Invalid ZIP64 directory.');stream.seek(loc);b=stream.read(20);require(b[:4]==b'PK\x06\x07','Invalid ZIP64 locator.');disk,off,disks=struct.unpack_from('<IQI',b,4);require(disk==0 and disks==1,'Multi-volume ZIP64 is unsupported.');stream.seek(off);b=stream.read(56);require(len(b)==56 and b[:4]==b'PK\x06\x06','Invalid ZIP64 record.');count,cd_size,cd_offset=struct.unpack_from('<QQQ',b,32)
  require(count<=max_files and cd_size<=32*1024**2 and cd_offset+cd_size<=size,'ZIP directory exceeds the import limits.')

def scan(agent,data):
 row=read(agent,data.get('id'));require(row['state'] in ('uploading','review','failed','interrupted'),'This import cannot be scanned.',409)
 require(row['uploads'] and all(u['complete'] for u in row['uploads']),'Finish uploading every file before reviewing.')
 require(not agent.busy,'Wait for the current import or provisioning job.',409)
 row.update(state='processing',message='Indexing local files…',updated_at=time.time());write(agent,row);agent.busy=True
 threading.Thread(target=contextvars.copy_context().run,args=(scan_worker,agent,row['id']),daemon=True).start();return {'ok':True}

def scan_worker(agent,key):
 row=read(agent,key);files=[];notes=[];total=0;previous=row.get('files',[])
 try:
  def add(stream,size,name):
   nonlocal total
   require(len(files)<MAX_FILES,'Too many files across this import.');total+=size;require(total<=MAX_TOTAL,'Expanded import exceeds 64 GiB.')
   target,kind=destination(name)
   if kind=='reference':files.append({'id':str(len(files)),'source':name,'bytes':size,'kind':'reference','destination':None,'included':False,'audience':'server'});return
   info=cache_stream(agent,stream,size);files.append(inspect_file(agent,info,name,len(files)))
  for index,u in enumerate(row['uploads']):
   row.update(job_file=index+1,job_files=len(row['uploads']),message='Indexing '+u['name']);write(agent,row)
   if not u.get('sha256') or not cache_path(agent,u['sha256']).is_file():
    path=safe(folder(agent,key),'uploads/'+u['id']);sha=hashlib.sha256();md5=hashlib.md5(usedforsecurity=False)
    with path.open('rb') as stream:
     while block:=stream.read(1024**2):sha.update(block);md5.update(block)
    require(path.stat().st_size==u['bytes'],'Upload is incomplete.');u.update(sha256=sha.hexdigest(),md5=md5.hexdigest());write(agent,row)
    target=cache_path(agent,u['sha256']);target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():require(agent.repo.verified(target,u),'Cached upload failed verification.');path.unlink()
    else:os.replace(path,target)
   path=asset(agent,u)
   if PurePosixPath(u['name']).suffix.lower()=='.zip':
    zip_limits(path)
    with zipfile.ZipFile(path) as archive:
     members=archive.infolist();require(len(files)+len(members)<=MAX_FILES,'Too many files in this package.')
     expanded=sum(i.file_size for i in members);require(expanded<=MAX_TOTAL-total and shutil.disk_usage(agent.root).free>expanded+256*1024**2,'The expanded ZIP exceeds available space or the import limit.')
     for member in members:
      name=member.filename.rstrip('/');safe(Path('/archive'),name);mode=(member.external_attr>>16)&0xffff
      require(stat.S_IFMT(mode) in (0,stat.S_IFREG,stat.S_IFDIR) and not member.flag_bits&1,'Links, special files and encrypted archives are unsupported.')
      if member.is_dir():continue
      require(member.file_size<=MAX_FILE,'An archive member exceeds 16 GiB.')
      with archive.open(member) as stream:add(stream,member.file_size,name)
      if len(files)%25==0:row.update(message='Indexed '+str(len(files))+' files from '+u['name']);write(agent,row)
   else:
    target,kind=destination(u['name']);files.append(inspect_file(agent,{k:u[k] for k in ('sha256','md5','bytes')},u['name'],len(files)));total+=u['bytes']
  if any(r['kind']=='reference' for r in files):notes.append('Documentation, installers, nested archives and unsupported files are retained only in their original upload; they will not be installed.')
  if any(r['kind']=='settings' for r in files):notes.append('Only supported gameplay settings are imported from settings.tml. Network, passwords, vault layout and service settings remain managed.')
  if any(r['kind']=='unplaced' for r in files):notes.append('Some data files need a destination selected below before inclusion.')
  if any(r.get('destination','').startswith('database/') for r in files if r.get('destination')):notes.append('Native database files are copied as supplied. Stop the source server before copying persistence files.')
  notes.append('This checks file structure and declared HAK/TLK dependencies. It does not repair scripts or certify gameplay compatibility. Custom NWNX binaries and installer scripts are not installed.')
  # Retain choices only for identical resources after adding missing dependencies.
  draft=row.get('draft',{});old={}
  for f in previous:
   if f['id'] in draft.get('files',{}):old.setdefault((f['source'],f.get('sha256')),[]).append(draft['files'][f['id']])
  draft['files']={f['id']:copy.deepcopy(old[(f['source'],f.get('sha256'))][0]) for f in files if len(old.get((f['source'],f.get('sha256')),[]))==1}
  row.update(files=files,draft=draft,notes=notes,state='review',file_count=len(files),bytes=total,message='Check dependencies, choose the server setup and review your template.',updated_at=time.time());write(agent,row)
 except Exception as error:
  row.update(state='failed',message=str(error) if isinstance(error,(Fault,zipfile.BadZipFile)) else 'Import could not be indexed. Check the package or retry.',updated_at=time.time());write(agent,row)
 finally:agent.busy=False

def detail(agent,data):
 from .plugins import CATALOG
 row=read(agent,data.get('id'));uploads=[]
 for u in row['uploads']:
  path=upload_path(agent,row,u);offset=path.stat().st_size if path.is_file() else 0
  uploads.append({k:u[k] for k in ('id','name','bytes','complete')}|{'offset':offset,'sha256':u.get('sha256')})
 return summary(row)|{'files':row.get('selection',row.get('files',[])) if row['state']=='ready' else row.get('files',[]),'notes':row.get('notes',[]),'uploads':uploads,'revision':checksum(row),'draft':row.get('draft',{}),'upload_extensions':sorted(UPLOAD_EXT),'plugin_catalog':CATALOG['plugins'],'manifest':row.get('manifest',{}).get('manifest',{}).get('requirements',{})}

def save_draft(agent,data):
 row=read(agent,data.get('id'));require(row['state']=='review' and data.get('revision')==checksum(row),'The import changed. Reopen it before saving.',409)
 draft=data.get('draft');require(isinstance(draft,dict) and set(draft)<={'files','module','database','nwnx_enabled','plugins','step'},'Invalid import draft.')
 edits=draft.get('files',{});require(isinstance(edits,dict) and len(edits)<=MAX_FILES and set(edits)<={f['id'] for f in row['files']},'Invalid file choices.')
 for value in edits.values():
  require(isinstance(value,dict) and set(value)<={'included','destination','audience'},'Invalid file choice.')
  require('included' not in value or type(value['included']) is bool,'Invalid file inclusion.')
  require('destination' not in value or value['destination'] is None or isinstance(value['destination'],str) and len(value['destination'])<=200,'Invalid destination.')
  require('audience' not in value or value['audience'] in ('server','client','both'),'Invalid audience.')
 require(isinstance(draft.get('module',''),str) and len(draft.get('module',''))<=160,'Invalid starting module.')
 require(draft.get('database','sqlite') in ('sqlite','mariadb') and type(draft.get('nwnx_enabled',True)) is bool and draft.get('step','files') in ('files','setup','review'),'Invalid server setup.')
 plugin_choices(draft,strict=False)
 row.update(draft=copy.deepcopy(draft),updated_at=time.time());write(agent,row);return {'ok':True,'revision':checksum(row)}

def plugin_choices(data,strict=True):
 from .plugins import NAMES
 database=data.get('database','sqlite');enabled=data.get('nwnx_enabled',True)
 names=data.get('plugins',['Administration','Util','ServerLogRedirector']+(['SQL'] if database=='mariadb' else []))
 require(type(enabled) is bool and isinstance(names,list) and len(names)<=len(NAMES) and all(isinstance(n,str) and n in NAMES for n in names) and len(set(names))==len(names),'Choose plugins from the official bundled list.')
 if strict:require(database!='mariadb' or enabled and 'SQL' in names,'MariaDB requires NWNX and its SQL plugin.')
 return sorted(set(names)|({'ServerLogRedirector'} if enabled else set())) if enabled else []

def dependency_report(row,data):
 edits=data.get('files',{});require(isinstance(edits,dict),'Invalid file choices.')
 require(set(edits)<={f['id'] for f in row['files']},'Invalid file choices.')
 for v in edits.values():
  require(isinstance(v,dict) and set(v)<={'included','destination','audience'} and ('included' not in v or type(v['included']) is bool) and ('destination' not in v or v['destination'] is None or isinstance(v['destination'],str) and len(v['destination'])<=200) and ('audience' not in v or v['audience'] in ('server','client','both')),'Invalid file choice.')
 files=[f|edits.get(f['id'],{}) for f in row['files']];chosen=[f for f in files if f.get('included') and f.get('destination')];needed={};targets={}
 for f in chosen:targets.setdefault(f['destination'],[]).append(f)
 for f in chosen:
  if not f['destination'].startswith('modules/') or f.get('audience')!='server':continue
  deps=f.get('dependencies',{})
  paths=['hak/'+h.lower().removesuffix('.hak')+'.hak' for h in deps.get('haks',[]) if h]
  if deps.get('tlk'):paths.append('tlk/'+deps['tlk'].lower().removesuffix('.tlk')+'.tlk')
  for path in paths:needed.setdefault(path,[]).append(f['destination'][8:])
 dependencies=[]
 for path,modules in sorted(needed.items()):
  matches=targets.get(path,[]);server=any(f['audience'] in ('server','both') for f in matches);client=any(f['audience'] in ('client','both') for f in matches)
  dependencies.append({'path':path,'modules':modules,'server':server,'client':client,'ready':server and client and len(matches)==1})
 return {'dependencies':dependencies,'conflicts':[{'path':path,'sources':[f['source'] for f in matches]} for path,matches in targets.items() if len(matches)>1],
         'case_adjustments':[{'source':f['source'],'destination':f['destination']} for f in chosen if PurePosixPath(f['source']).name!=PurePosixPath(f['destination']).name and PurePosixPath(f['source']).name.lower()==PurePosixPath(f['destination']).name],
         'server_files':sum(f['audience'] in ('server','both') for f in chosen),'player_files':sum(f['audience'] in ('client','both') for f in chosen)}

def preview(agent,data):
 row=read(agent,data.get('id'));require(row['state']=='review' and data.get('revision')==checksum(row),'The import changed. Reopen its review.',409)
 report=dependency_report(row,data);report.update(blockers=[],ready=False)
 try:
  _,files,config,native,notes,database=review(agent,data)
  report.update(ready=True,module=config['module'],database=database,nwnx_enabled=config['nwnx_enabled'],plugins=plugin_choices(data),notes=notes,bytes=sum(f['bytes'] for f in files))
 except Fault as error:report['blockers'].append(str(error))
 report['validation']={'file_checks':'passed' if report['ready'] else 'blocked','provisioning':'not_run','startup':'not_run','player_entry':'not_run','gameplay':'not_run'}
 return report
def selected_files(row,data):
 changes=data.get('files',{});require(isinstance(changes,dict) and len(changes)<=MAX_FILES and set(changes)<={r['id'] for r in row['files']},'Invalid file choices.')
 selected=[];settings_files=[];seen=set()
 for source in row['files']:
  r=copy.deepcopy(source);edit=changes.get(r['id'],{});require(isinstance(edit,dict) and set(edit)<={'included','destination','audience'},'Invalid file choice.');r.update(edit)
  require(type(r['included']) is bool and r['audience'] in ('server','client','both'),'Invalid file audience.')
  if r['kind']=='settings':
   if r['included']:settings_files.append(r)
   continue
  if not r['included']:continue
  require(r['kind'] in ('game','unplaced') and r.get('sha256'),'Unsupported file cannot be installed.')
  dest=r['destination'];safe(Path('/module'),dest);parts=dest.split('/');ext=PurePosixPath(dest).suffix.lower().lstrip('.')
  require(len(parts)==2 and parts[0] in ROOT_EXT and ext in ROOT_EXT[parts[0]] and re.fullmatch('[a-z0-9][a-z0-9 _.,()+@!\u002d]{0,150}',parts[1]),'Choose a supported lowercase NWN destination.')
  require(PurePosixPath(source['source']).suffix.lower()=='.'+ext,'Keep the original file type.')
  require(r['audience']=='server' or parts[0] in CLIENT_ROOTS,'Server-only files cannot be included in player downloads.')
  require(dest not in seen,'Two files target '+dest+'. Exclude one or give it the correct destination.');seen.add(dest);selected.append(r)
 return selected,settings_files

def review(agent,data):
 row=read(agent,data.get('id'));require(row['state']=='review' and data.get('revision')==checksum(row),'The import changed. Open its review again.',409)
 files,tmls=selected_files(row,data);module=data.get('module');database=data.get('database','sqlite');require(database in ('sqlite','mariadb'),'Choose native persistence or MariaDB.')
 modules=[r for r in files if r['destination'].startswith('modules/') and r['audience']=='server'];require(module in [r['destination'][8:] for r in modules],'Choose an included starting module.')
 missing=[];server={r['destination'] for r in files if r['audience'] in ('server','both')};clients={r['destination'] for r in files if r['audience'] in ('client','both')}
 for entry in modules:
  deps=entry.get('dependencies') or module_dependencies(asset(agent,entry))
  wanted=['hak/'+name.lower().removesuffix('.hak')+'.hak' for name in deps['haks'] if name]
  if deps['tlk']:wanted.append('tlk/'+deps['tlk'].lower().removesuffix('.tlk')+'.tlk')
  for path in wanted:
   if path not in server or path not in clients:missing.append(entry['destination']+': '+path+' is required for both server and players')
 require(not missing,'Missing dependencies: '+'; '.join(missing[:12]))
 plugin_choices(data)
 config={'module':module,'server_name':re.sub('[^ -~]','',row['title'])[:64] or 'My world','public_server':False,'max_players':32,'pvp':1,'difficulty':3,'min_level':1,'max_level':40,'enforce_legal':True,'item_level':True,'nwnx_enabled':data.get('nwnx_enabled',True)}
 native={};notes=list(row['notes'])
 require(len(tmls)<=1,'More than one settings.tml was supplied. Import one configuration per package.')
 if tmls:
  require(tmls[0]['bytes']<=2*1024**2,'Settings file is too large.');doc=settings.parse(asset(agent,tmls[0]).read_bytes())
  for key,value in settings.native_values(doc).items():native[key]=value
  for key,(label,group,kind,tml,bounds) in settings.CORE.items():
   if key in ('server_name','public_server'):continue
   value=settings.lookup(doc,tml,config[key]);settings.validate_value({'label':label,'type':kind,'constraints':{'min':bounds[0],'max':bounds[1]} if bounds else {}},value);config[key]=value
 require(config['min_level']<=config['max_level'],'Minimum level cannot exceed maximum level.')
 native[settings.SLEEP]=255
 return row,files,config,native,notes,database

def finalize(agent,data):
 require(data.get('confirm') is True,'Confirm the reviewed module import.');row,files,config,native,notes,database=review(agent,data)
 # Only managed, typed settings enter the deployable local copy.
 import tomlkit
 doc=tomlkit.document()
 for key,value in native.items():settings.put(doc,key,value)
 raw=tomlkit.dumps(doc).encode();info=cache_stream(agent,io.BytesIO(raw),len(raw))
 server=[{k:r[k] for k in ('sha256','md5','bytes')}|{'path':r['destination']} for r in files if r['audience'] in ('server','both')]+[info|{'path':'settings.tml'}]
 clients=[{k:r[k] for k in ('sha256','md5','bytes')}|{'path':r['destination']} for r in files if r['audience'] in ('client','both')]
 requirements={'config':config,'database':database,'memory_gib':2,'plugins':plugin_choices(data),'installation_notes':notes,'local_import':row['id'],'client_files':clients}
 manifest={'schema':'worldkeeper.manifest/v1','entity_id':'local:'+row['id'],'audience':'server','files':server,'bytes':sum(r['bytes'] for r in server),'requirements':requirements,'blockers':[]}
 row.update(state='ready',module=config['module'],database=database,manifest={'manifest':manifest,'sha256':checksum(manifest)},selection=files,updated_at=time.time(),message='Ready for local provisioning.');write(agent,row);agent.audit(None,'Local module imported',row['title']);return summary(row)
def manifest(agent,key):
 row=read(agent,key);require(row['state']=='ready','Review the local module before provisioning.',409);return row['manifest']
def remove(agent,data):
 row=read(agent,data.get('id'));require(data.get('confirm') is True and data.get('title')==row['title'],'Type the exact title to delete this local import.')
 require(row['state']!='processing' and not agent.busy,'Wait for current preparation to finish.',409)
 shutil.rmtree(folder(agent,row['id']));purge_json(folder(agent,row['id']));agent.audit(None,'Local import removed',row['title']);return {'ok':True,'message':'Local import removed. Provisioned instances and the central repository are unchanged.'}
def favorite(agent,data):
 row=read(agent,data.get('id'));require(type(data.get('saved')) is bool and row['state']!='processing','Invalid favorite change.');row['favorite']=data['saved'];write(agent,row);return summary(row)

class ZipSink:
 def __init__(self):self.parts=[];self.position=0
 def write(self,data):self.parts.append(data);self.position+=len(data);return len(data)
 def tell(self):return self.position
 def flush(self):pass
 def take(self):parts=self.parts;self.parts=[];return parts

def player_files(agent,key):
 w=agent.world(key);require(w['edition'].startswith('local:'),'This server uses repository player downloads.',404)
 m=read_json(safe(agent.root,'instances/'+w['id']+'/manifest.json'))['manifest'];files=m['requirements'].get('client_files',[])
 for f in files:
  require(f['path'].split('/')[0] in CLIENT_ROOTS,'Invalid player file.');path=cache_path(agent,f['sha256']);require(path.is_file() and path.stat().st_size==f['bytes'],'Player file is missing or changed.',409)
 return files

def player_zip(agent,files):
 sink=ZipSink()
 with zipfile.ZipFile(sink,'w',compression=zipfile.ZIP_STORED,allowZip64=True) as archive:
  archive.writestr('README.txt','Required player files for your local NWN module. Copy each folder into your Neverwinter Nights user directory. These are the original imported files.\n');yield from sink.take()
  archive.writestr('worldkeeper-client-files.json',json.dumps({'files':files},indent=2));yield from sink.take()
  for info in files:
   digest=hashlib.sha256()
   with cache_path(agent,info['sha256']).open('rb') as source,archive.open(info['path'],'w',force_zip64=True) as target:
    yield from sink.take()
    while block:=source.read(1024**2):digest.update(block);target.write(block);yield from sink.take()
    require(digest.hexdigest()==info['sha256'],'Player file failed integrity verification.')
 yield from sink.take()

def drop_upload(agent,data):
 row=read(agent,data.get('id'));require(row['state'] in ('uploading','review','failed','interrupted') and data.get('confirm') is True,'Confirm removing an upload from this unfinished import.')
 token=ident(data.get('upload'));require(any(u['id']==token for u in row['uploads']),'Upload not found.',404)
 safe(folder(agent,row['id']),'uploads/'+token).unlink(missing_ok=True);row['uploads']=[u for u in row['uploads'] if u['id']!=token];row.update(state='uploading',message='Upload removed. Index the remaining files again.');write(agent,row);return {'ok':True}

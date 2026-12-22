"""Portable world archives. Payloads are data, never host programs or SQL scripts."""
import base64,datetime,decimal,hashlib,json,os,re,shutil,stat,zipfile
from pathlib import Path
from .common import Fault,require,safe
from .database_seed import validate_seed

FORMAT='worldkeeper.world/v1'
MAX_BYTES=64*1024**3
MAX_FILES=100000
MAX_METADATA=16*1024**2
CHUNK=1024**2

def digest(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(CHUNK),b''):h.update(b)
 return h.hexdigest()

def files(root):
 root=Path(root)
 if not root.exists():return
 require(not root.is_symlink(),'Cannot export a symbolic link.')
 for base,dirs,names in os.walk(root,followlinks=False):
  for name in sorted(dirs+names):
   p=Path(base)/name;s=p.lstat()
   require(stat.S_ISDIR(s.st_mode) or stat.S_ISREG(s.st_mode),'Export contains a link or special file; preserve it with a host backup first.')
   if stat.S_ISREG(s.st_mode):yield p.relative_to(root).as_posix(),p

def write_archive(target,metadata,payload):
 """Write, fsync and fully verify before the archive can be used for removal."""
 target=Path(target);pending=target.with_suffix('.partial');inventory=[];total=0;seen=set();payload=list(payload)
 require(shutil.disk_usage(target.parent).free>sum(p.stat().st_size for _,p in payload)+256*1024**2,'Insufficient space for a verified world export.',409)
 try:
  with pending.open('xb') as out:
   os.chmod(pending,0o600)
   with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=3,allowZip64=True) as z:
    for name,path in payload:
     safe(Path('/worldkeeper-archive-check'),name)
     require(name!='worldkeeper-export.json' and name.casefold() not in seen,'Conflicting export paths.');seen.add(name.casefold())
     size=path.stat().st_size;total+=size
     require(total<=MAX_BYTES and len(seen)<=MAX_FILES,'World exceeds the portable export limit (64 GiB / 100,000 files).')
     h=hashlib.sha256();count=0;before=path.stat()
     with path.open('rb') as source,z.open(name,'w',force_zip64=True) as dest:
      for block in iter(lambda:source.read(CHUNK),b''):h.update(block);dest.write(block);count+=len(block)
     after=path.stat();require(count==size and (before.st_ino,before.st_size,before.st_mtime_ns)==(after.st_ino,after.st_size,after.st_mtime_ns),'Files changed during export. Stop the world and retry.',409)
     inventory.append({'path':name,'bytes':count,'sha256':h.hexdigest()})
    descriptor=dict(metadata,format=FORMAT,files=inventory,bytes=total)
    raw=json.dumps(descriptor,ensure_ascii=True).encode();require(len(raw)<=MAX_METADATA,'Export inventory is too large.')
    z.writestr('worldkeeper-export.json',raw)
   out.flush();os.fsync(out.fileno())
  inspect_archive(pending)
  os.replace(pending,target)
  return {'bytes':target.stat().st_size,'sha256':digest(target),'files':len(inventory)}
 finally:pending.unlink(missing_ok=True)

def inspect_archive(path,destination=None):
 """Validate exact inventory, limits, types and every hash before activation."""
 try:
  from .local_modules import zip_limits
  zip_limits(path,MAX_FILES+1)
  with zipfile.ZipFile(path) as z:
   entries=z.infolist();require(len(entries)<=MAX_FILES+1,'Too many archive entries.')
   seen={};total=0
   for f in entries:
    safe(Path('/worldkeeper-archive-check'),f.filename)
    mode=f.external_attr>>16
    require(not f.is_dir() and stat.S_IFMT(mode) in (0,stat.S_IFREG) and not f.flag_bits&1,'Encrypted archives, links and special files are not supported.')
    require(f.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED),'Unsupported archive compression.')
    require(f.filename.casefold() not in seen,'Duplicate archive paths.');seen[f.filename.casefold()]=f
    total+=f.file_size;require(total<=MAX_BYTES+MAX_METADATA,'Archive expands beyond 64 GiB.')
   entry=seen.get('worldkeeper-export.json');require(entry and entry.filename=='worldkeeper-export.json' and entry.file_size<=MAX_METADATA,'Choose a Worldkeeper world export ZIP.')
   if destination:require(shutil.disk_usage(Path(destination).parent).free>total+512*1024**2,'Insufficient space for the expanded world archive.',409)
   descriptor=json.loads(z.read(entry));require(descriptor.get('format')==FORMAT and isinstance(descriptor.get('files'),list),'Unsupported world export version.')
   inventory=descriptor['files'];require(len(inventory)==len(entries)-1,'Archive inventory is incomplete.')
   paths=set();length=0
   for f in inventory:
    require(isinstance(f,dict) and set(f)=={'path','bytes','sha256'},'Invalid archive file record.')
    name=f['path'];safe(Path('/worldkeeper-archive-check'),name)
    require(name.startswith(('instance/','cache/','database/')) and name not in paths,'Unexpected or repeated archive payload.');paths.add(name)
    info=seen.get(name.casefold());require(info and info.filename==name and type(f['bytes']) is int and info.file_size==f['bytes'] and re.fullmatch('[a-f0-9]{64}',f['sha256']),'Invalid archive inventory.')
    length+=f['bytes'];h=hashlib.sha256();count=0
    target=safe(destination,name) if destination else None
    if target:target.parent.mkdir(parents=True,exist_ok=True)
    out=target.open('xb') if target else None
    try:
     if target:target.chmod(0o600)
     with z.open(info) as src:
      for block in iter(lambda:src.read(CHUNK),b''):
       count+=len(block);require(count<=f['bytes'],'Archive size changed.');h.update(block)
       if out:out.write(block)
     require(count==f['bytes'] and h.hexdigest()==f['sha256'],'Archive checksum verification failed.')
    finally:
     if out:out.close()
   require(length==descriptor.get('bytes'),'Incorrect archive size.')
   return descriptor
 except (zipfile.BadZipFile,UnicodeError,ValueError,KeyError,TypeError) as e:
  raise Fault('Invalid or damaged world export archive.') from e

def encode_value(value):
 if value is None or type(value) in (str,int,float):return value
 if isinstance(value,bytes):return {'type':'bytes','value':base64.b64encode(value).decode()}
 if isinstance(value,decimal.Decimal):return {'type':'decimal','value':str(value)}
 if isinstance(value,(datetime.datetime,datetime.date,datetime.time)):return {'type':'temporal','value':str(value)}
 if isinstance(value,datetime.timedelta):
  micros=round(value.total_seconds()*1000000);sign='-' if micros<0 else '';micros=abs(micros);secs,micro=divmod(micros,1000000);hours,secs=divmod(secs,3600);minutes,secs=divmod(secs,60)
  return {'type':'temporal','value':f'{sign}{hours:02}:{minutes:02}:{secs:02}.{micro:06}'}
 raise Fault('This database contains a value type that needs a manual export. Nothing will be removed.')

def decode_value(value):
 if value is None or type(value) in (str,int,float):return value
 require(isinstance(value,dict) and set(value)=={'type','value'} and isinstance(value['value'],str),'Invalid database value.')
 if value['type']=='bytes':return base64.b64decode(value['value'],validate=True)
 if value['type']=='decimal':return decimal.Decimal(value['value'])
 require(value['type']=='temporal' and len(value['value'])<=64,'Invalid database value.')
 return value['value']

def validate_tables(tables):
 require(isinstance(tables,list) and len(tables)<=100,'Portable database export supports up to 100 ordinary tables.')
 for table in tables:
  try:validate_seed({'version':1,'tables':[{'name':table['name'],'create':table['create'],'columns':table['columns'],'rows':[]}]})
  except (ValueError,KeyError,TypeError) as e:raise Fault('This database table structure is unsupported by portable export/import. Use a full host backup; no original world is removed.',409) from e
  ddl=table['create'];require(re.search(r'\bENGINE=(?:InnoDB|MyISAM|Aria|MEMORY)\b',ddl,re.I),'Unsupported database storage engine.')
  require(not re.search(r'\b(?:UNION|PARTITION|TABLESPACE|DEFINER|FEDERATED|CONNECT|S3)\b',re.sub(r"`[^`]*`|'(?:''|[^'])*'",' ',ddl),re.I),'Database table needs a manual backup.')
 require(len({t['name'] for t in tables})==len(tables),'Duplicate database tables.')

def export_database(connection,folder):
 """Logical data, binary-safe. Reject unsupported objects rather than omit them."""
 import pymysql
 folder=Path(folder);folder.mkdir(parents=True)
 with connection.cursor() as c:
  c.execute('SELECT DATABASE()');schema=c.fetchone()[0]
  for table in ('VIEWS','TRIGGERS','ROUTINES','EVENTS'):
   column={'VIEWS':'TABLE_SCHEMA','TRIGGERS':'TRIGGER_SCHEMA','ROUTINES':'ROUTINE_SCHEMA','EVENTS':'EVENT_SCHEMA'}[table]
   c.execute('SELECT COUNT(*) FROM information_schema.'+table+' WHERE '+column+'=%s',(schema,))
   require(c.fetchone()[0]==0,'This world uses database views, triggers, routines or events. Portable export cannot yet preserve those objects; use a full host backup. Nothing will be removed.',409)
  c.execute("SET time_zone='+00:00'");c.execute('SHOW FULL TABLES');rows=c.fetchall();tables=[]
  for name,kind in rows:
   require(kind=='BASE TABLE' and re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,63}',name),'Unsupported database table.')
   c.execute('SHOW CREATE TABLE `'+name+'`');ddl=c.fetchone()[1].replace('CREATE TABLE `','CREATE TABLE IF NOT EXISTS `',1)
   c.execute('SHOW FULL COLUMNS FROM `'+name+'`');columns=[r[0] for r in c.fetchall() if 'GENERATED' not in r[6].upper()]
   table={'name':name,'create':ddl,'columns':columns};validate_tables([table]);tables.append(table)
  validate_tables(tables)
 for table in tables:
  count=0;size=0
  with connection.cursor(pymysql.cursors.SSCursor) as c:
   c.execute('SELECT '+','.join('`'+n+'`' for n in table['columns'])+' FROM `'+table['name']+'`')
   with (folder/(table['name']+'.jsonl')).open('x') as out:
    while True:
     batch=c.fetchmany(256)
     if not batch:break
     for row in batch:
      raw=json.dumps([encode_value(v) for v in row],allow_nan=False)+'\n';require(len(raw.encode())<=MAX_METADATA,'Database row is too large for portable export.')
      out.write(raw);size+=len(raw.encode());count+=1;require(size<=MAX_BYTES,'Database export exceeds its size limit.')
   table['rows']=count
 return tables

def import_database(connection,folder,tables):
 validate_tables(tables)
 with connection.cursor() as c:
  c.execute('SHOW TABLES');require(not c.fetchall(),'Database restoration requires a new empty schema.',409)
  c.execute("SET time_zone='+00:00'");c.execute('SET FOREIGN_KEY_CHECKS=0')
  try:
   for table in tables:c.execute(table['create'])
   for table in tables:
    count=0;query='INSERT INTO `'+table['name']+'` ('+','.join('`'+n+'`' for n in table['columns'])+') VALUES ('+','.join(['%s']*len(table['columns']))+')'
    with safe(folder,table['name']+'.jsonl').open() as source:
     while True:
      raw=source.readline(MAX_METADATA+1)
      if not raw:break
      require(len(raw)<=MAX_METADATA,'Oversized database row.');values=json.loads(raw);require(isinstance(values,list) and len(values)==len(table['columns']),'Invalid database row.')
      c.execute(query,[decode_value(v) for v in values]);count+=1
    require(count==table['rows'],'Database row count did not match the export.')
  finally:c.execute('SET FOREIGN_KEY_CHECKS=1')

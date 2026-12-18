import re

def validate_seed(seed):
 def check(v):
  if not v:raise ValueError('Invalid clean database recipe.')
 check(isinstance(seed,dict) and set(seed)=={'version','tables'} and seed['version']==1)
 check(isinstance(seed['tables'],list) and 0<len(seed['tables'])<=100)
 names=set()
 for t in seed['tables']:
  check(isinstance(t,dict) and set(t)=={'name','create','columns','rows'})
  name=t['name'];check(isinstance(name,str) and re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,63}',name) and name not in names);names.add(name)
  ddl=t['create'];check(isinstance(ddl,str) and len(ddl)<=100000 and ddl.startswith('CREATE TABLE IF NOT EXISTS `'+name+'` ('))
  # DDL is curated, pinned and executed as the new schema's restricted account.
  # Disallow multi-statements, cross-schema references and executable clauses.
  keywords=re.sub(r"`[^`]*`|'(?:''|[^'])*'",' ',ddl)
  check(not any(s in ddl for s in (';','/*','--','`.', '.`')) and not re.search(r'\b(?:SELECT|GRANT|REVOKE|DATABASE|USER|PROCEDURE|TRIGGER|OUTFILE|INFILE|DIRECTORY|CONNECTION)\b',keywords,re.I))
  check(isinstance(t['columns'],list) and 0<len(t['columns'])<=128 and len(set(t['columns']))==len(t['columns']) and all(isinstance(c,str) and re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,63}',c) for c in t['columns']))
  check(isinstance(t['rows'],list) and len(t['rows'])<=100000)
  for row in t['rows']:check(isinstance(row,list) and len(row)==len(t['columns']) and all(v is None or type(v) in (str,int,float) for v in row))
 return seed

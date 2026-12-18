"""Bounded GFF 3.2 codec. Unknown fields and untouched scalar bytes survive edits.

No pickle, executable payloads, filesystem paths, or dependency on the Toolset.
Structures are ordered lists so repeated labels are preserved too.
"""
from dataclasses import dataclass
import struct

LIMIT=16*1024*1024
NUM={0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'Q',7:'q',8:'f',9:'d'}
NAMES=('byte','char','word','short','dword','int','dword64','int64','float','double',
       'string','resref','localized_string','binary','struct','list','orientation','vector')

class Invalid(ValueError):pass

@dataclass
class Field:
 kind:int
 value:object
 raw:bytes=None
 def replace(self,value):self.value=value;self.raw=None

@dataclass
class Node:
 kind:int
 fields:list
 def field(self,label):
  found=[f for k,f in self.fields if k==label]
  if len(found)>1:raise Invalid('Ambiguous field: '+label)
  return found[0] if found else None
 def get(self,label,default=None):
  f=self.field(label);return f.value if f else default
 def set(self,label,value,kind=None):
  f=self.field(label)
  if f:f.replace(value)
  elif kind is not None:self.fields.append((label,Field(kind,value)))
  else:raise Invalid('Missing field: '+label)

def _check(ok,message='Invalid or truncated GFF data.'):
 if not ok:raise Invalid(message)

class Reader:
 def __init__(self,data):
  _check(isinstance(data,bytes) and 56<=len(data)<=LIMIT)
  _check(data[4:8]==b'V3.2','Only GFF 3.2 character files are supported.')
  self.data=data;self.file_type=data[:4];self.blocks=[];self.visits=0
  headers=struct.unpack_from('<12I',data,8)
  for n,size in enumerate((12,12,16,1,1,1)):
   off,count=headers[n*2:n*2+2];length=count*size
   _check(off>=56 and off+length<=len(data))
   self.blocks.append(memoryview(data)[off:off+length])
  self.counts=headers[1::2];_check(0<self.counts[0]<=100000 and self.counts[1]<=200000)
  self.root=self.node(0,())
 def read(self,block,offset,length):
  data=self.blocks[block];_check(0<=offset<=len(data) and 0<=length<=len(data)-offset)
  return bytes(data[offset:offset+length])
 def uint(self,block,offset):return struct.unpack('<I',self.read(block,offset,4))[0]
 def node(self,index,parents):
  _check(index<self.counts[0] and len(parents)<64 and index not in parents,'Cyclic or excessively deep GFF.')
  self.visits+=1;_check(self.visits<=100000,'Too many GFF structures.')
  kind,off,count=struct.unpack('<III',self.read(0,index*12,12));_check(count<=self.counts[1])
  indices=[] if count==0 else [off] if count==1 else struct.unpack('<'+'I'*count,self.read(4,off,count*4))
  result=Node(kind,[])
  for i in indices:
   _check(i<self.counts[1]);typ,label,ptr=struct.unpack('<III',self.read(1,i*12,12))
   _check(typ<len(NAMES) and label<self.counts[2],'Unsupported GFF field type or label.')
   name=self.read(2,label*16,16).split(b'\0',1)[0].decode('ascii')
   raw=None
   if typ in NUM:
    size=struct.calcsize(NUM[typ]);raw=self.read(1,i*12+8,4) if size<=4 else self.read(3,ptr,size)
    value=struct.unpack('<'+NUM[typ],raw[:size])[0]
   elif typ in (10,11,13):
    prefix=1 if typ==11 else 4
    length=self.read(3,ptr,1)[0] if prefix==1 else self.uint(3,ptr)
    raw=self.read(3,ptr,prefix+length);payload=raw[prefix:]
    value=payload if typ==13 else payload.decode('utf8','surrogateescape')
   elif typ==12:
    length=self.uint(3,ptr);raw=self.read(3,ptr,4+length);_check(length>=8)
    ref,count=struct.unpack_from('<II',raw,4);pos=12;entries=[];_check(count<=10000)
    for _ in range(count):
     _check(pos+8<=len(raw));key,n=struct.unpack_from('<II',raw,pos);pos+=8;_check(pos+n<=len(raw))
     entries.append((key,raw[pos:pos+n].decode('utf8','surrogateescape')));pos+=n
    _check(pos==len(raw));value={'strref':ref,'strings':entries}
   elif typ==14:value=self.node(ptr,parents+(index,))
   elif typ==15:
    count=self.uint(5,ptr);_check(count<=100000)
    ids=struct.unpack('<'+'I'*count,self.read(5,ptr+4,count*4))
    value=[self.node(n,parents+(index,)) for n in ids]
   else:
    size=16 if typ==16 else 12;raw=self.read(3,ptr,size);value=list(struct.unpack('<'+'f'*(size//4),raw))
   result.fields.append((name,Field(typ,value,raw)))
  return result

def loads(data):
 r=Reader(data);return r.file_type,r.root

def dumps(file_type,root):
 _check(isinstance(file_type,bytes) and len(file_type)==4)
 structs=[];fields=[];labels=[];label_ids={};data=bytearray();field_indices=bytearray();list_indices=bytearray()
 def blob(value):
  off=len(data);data.extend(value);_check(len(data)<=LIMIT);return off
 def node(value,parents):
  _check(isinstance(value,Node) and id(value) not in parents and len(parents)<64)
  _check(0<=value.kind<=0xffffffff and len(structs)<100000)
  index=len(structs);structs.append(None);ids=[]
  for name,field in value.fields:
   encoded=name.encode('ascii');_check(0<len(encoded)<=16 and b'\0' not in encoded)
   if name not in label_ids:label_ids[name]=len(labels);labels.append(encoded.ljust(16,b'\0'))
   typ=field.kind;v=field.value;raw=field.raw;_check(0<=typ<len(NAMES))
   if typ in NUM:
    if raw is None:raw=struct.pack('<'+NUM[typ],v)
    ptr=int.from_bytes(raw.ljust(4,b'\0'),'little') if len(raw)<=4 else blob(raw)
   elif typ in (10,11,13):
    if raw is None:
     payload=v if typ==13 else v.encode('utf8','surrogateescape')
     _check(typ!=11 or len(payload)<=255)
     raw=(bytes([len(payload)]) if typ==11 else struct.pack('<I',len(payload)))+payload
    ptr=blob(raw)
   elif typ==12:
    if raw is None:
     payload=struct.pack('<II',v['strref'],len(v['strings']))
     for key,text in v['strings']:
      text=text.encode('utf8','surrogateescape');payload+=struct.pack('<II',key,len(text))+text
     raw=struct.pack('<I',len(payload))+payload
    ptr=blob(raw)
   elif typ==14:ptr=node(v,parents+(id(value),))
   elif typ==15:
    children=[node(n,parents+(id(value),)) for n in v]
    ptr=len(list_indices);list_indices.extend(struct.pack('<I',len(children)))
    for child in children:list_indices.extend(struct.pack('<I',child))
   else:ptr=blob(raw if raw is not None else struct.pack('<'+'f'*(4 if typ==16 else 3),*v))
   ids.append(len(fields));fields.append(struct.pack('<III',typ,label_ids[name],ptr));_check(len(fields)<=200000)
  off=ids[0] if len(ids)==1 else len(field_indices)
  if len(ids)>1:
   for i in ids:field_indices.extend(struct.pack('<I',i))
  structs[index]=struct.pack('<III',value.kind,off,len(ids));return index
 node(root,());blocks=[b''.join(structs),b''.join(fields),b''.join(labels),data,field_indices,list_indices]
 counts=[len(structs),len(fields),len(labels),len(data),len(field_indices),len(list_indices)]
 offset=56;header=bytearray(file_type+b'V3.2')
 for b,count in zip(blocks,counts):header.extend(struct.pack('<II',offset,count));offset+=len(b)
 _check(offset<=LIMIT,'Character exceeds the supported file size.')
 return bytes(header)+b''.join(blocks)

def localized(value):
 if isinstance(value,str):return value
 if not isinstance(value,dict):return ''
 strings=value.get('strings',[])
 return next((v for k,v in strings if k in (0,1)),strings[0][1] if strings else '')

"""Per-world Unix sockets to a local DB or verified external MariaDB TLS.

Only the initial authentication packet sequence is translated. SQL traffic is
opaque; no credentials, statements or result data are logged or retained.
"""
import asyncio, ssl, threading
from .common import require
SSL=0x800
COMPRESS=0x20 | (1<<26)

def uncompressed_greeting(hello,low):
    hello[low:low+2]=(int.from_bytes(hello[low:low+2],'little')&~0x20).to_bytes(2,'little')
    hello[low+5:low+7]=(int.from_bytes(hello[low+5:low+7],'little')&~(1<<10)).to_bytes(2,'little')

async def packet(reader):
    head=await asyncio.wait_for(reader.readexactly(4),10)
    size=int.from_bytes(head[:3],'little')
    require(0<size<=1024*1024,'Invalid database handshake.',503)
    return head[3],bytearray(await asyncio.wait_for(reader.readexactly(size),10))

async def send(writer,sequence,payload):
    writer.write(len(payload).to_bytes(3,'little')+bytes([sequence%256])+payload)
    await writer.drain()

async def secure(reader,writer,upreader,upwriter,context,hostname,allowed_user):
    seq,hello=await packet(upreader)
    require(seq==0 and hello[0]==10,'Unexpected database greeting.',503)
    low=hello.index(0,1)+14
    require(len(hello)>low+7,'Incomplete database greeting.',503)
    flags=int.from_bytes(hello[low:low+2],'little')
    require(flags&SSL,'Database TLS is unavailable.',503)
    hello[low:low+2]=(flags&~SSL).to_bytes(2,'little')
    uncompressed_greeting(hello,low)
    await send(writer,0,hello)
    seq,auth=await packet(reader)
    require(seq==1 and len(auth)>32,'Invalid database authentication.',503)
    username=bytes(auth[32:auth.index(0,32)]).decode('ascii')
    require(allowed_user(username),'Database account does not belong to this socket.',403)
    flags=int.from_bytes(auth[:4],'little')
    require(not flags&COMPRESS,'Compressed database protocol is not allowed through a world socket.',403)
    require(not flags&SSL,'Use the protected local database socket.',503)
    auth[:4]=(flags|SSL).to_bytes(4,'little')
    await send(upwriter,1,auth[:32])
    # No authentication bytes leave this process before chain/hostname validation.
    await upwriter.start_tls(context,server_hostname=hostname,ssl_handshake_timeout=5)
    await send(upwriter,2,auth)
    for _ in range(8):
        seq,response=await packet(upreader)
        await send(writer,seq-1,response)
        if response[0]==0:return True
        if response[0]==255:return False
        require(response[0] in (1,254),'Unsupported database authentication.',503)
        seq,response=await packet(reader)
        await send(upwriter,seq+1,response)
    raise ValueError('Database authentication did not complete')

async def private(reader,writer,upreader,upwriter,allowed_user):
    seq,hello=await packet(upreader)
    require(seq==0 and hello[0]==10,'Unexpected database greeting.',503)
    low=hello.index(0,1)+14;require(len(hello)>low+7,'Incomplete database greeting.',503)
    flags=int.from_bytes(hello[low:low+2],'little');hello[low:low+2]=(flags&~SSL).to_bytes(2,'little')
    uncompressed_greeting(hello,low)
    await send(writer,0,hello);seq,auth=await packet(reader)
    require(seq==1 and len(auth)>32,'Invalid database authentication.',503)
    username=bytes(auth[32:auth.index(0,32)]).decode('ascii')
    require(allowed_user(username) and not int.from_bytes(auth[:4],'little')&(SSL|COMPRESS),'This account cannot use this private socket.',403)
    await send(upwriter,seq,auth)
    for _ in range(8):
        seq,response=await packet(upreader);await send(writer,seq,response)
        if response[0]==0:return True
        if response[0]==255:return False
        require(response[0] in (1,254),'Unsupported database authentication.',503)
        seq,response=await packet(reader);await send(upwriter,seq,response)
    raise ValueError('Database authentication did not complete')

async def client_packets(reader,writer):
    sequence=0
    while True:
        header=await asyncio.wait_for(reader.readexactly(4),3600);length=int.from_bytes(header[:3],'little')
        require(header[3]==sequence and (length>0 or sequence>0),'Invalid database command sequence.',503)
        first=await reader.readexactly(1) if length else b''
        require(not(sequence==0 and first[0]==0x11),'Changing accounts through a world socket is forbidden.',403)
        writer.write(header+first);left=length-len(first)
        while left:
            block=await asyncio.wait_for(reader.readexactly(min(left,65536)),60);writer.write(block);await writer.drain();left-=len(block)
        await writer.drain()
        sequence=(sequence+1)%256 if length==0xffffff else 0

class Relay:
    def __init__(self,root,config,allowed,allowed_user):
        self.root=root;self.config=config;self.allowed=allowed;self.allowed_user=allowed_user;self.servers={};self.tasks={}
        self.context=None
        if not config.get('unix_socket'):
            self.context=ssl.create_default_context(cafile=config['ca']);self.context.minimum_version=ssl.TLSVersion.TLSv1_2
        self.loop=asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever,name='mariadb-tls',daemon=True).start()
    async def client(self,world,reader,writer):
        active=self.tasks.setdefault(world,set());task=asyncio.current_task();up=None;pumps=[]
        if len(active)>=32 or sum(map(len,self.tasks.values()))>=128 or not self.allowed(world):
            writer.close();return
        active.add(task)
        try:
            if self.config.get('unix_socket'):
                source,up=await asyncio.wait_for(asyncio.open_unix_connection(self.config['unix_socket'],limit=65536),5)
                if not await private(reader,writer,source,up,lambda user:self.allowed_user(world,user)):return
            else:
                source,up=await asyncio.wait_for(asyncio.open_connection(self.config['host'],self.config.get('port',3306),limit=65536),5)
                if not await secure(reader,writer,source,up,self.context,self.config['host'],lambda user:self.allowed_user(world,user)):return
            async def pump(r,w):
                while True:
                    block=await asyncio.wait_for(r.read(65536),3600)
                    if not block:return
                    w.write(block);await w.drain()
            pumps=[asyncio.create_task(client_packets(reader,up)),asyncio.create_task(pump(source,writer))]
            await asyncio.wait(pumps,return_when=asyncio.FIRST_COMPLETED)
        except (Exception,asyncio.CancelledError):pass
        finally:
            for item in pumps:item.cancel()
            if pumps:await asyncio.gather(*pumps,return_exceptions=True)
            for stream in (writer,up):
                if stream:
                    stream.close()
                    try:await stream.wait_closed()
                    except Exception:pass
            active.discard(task)
    async def open(self,world):
        if world in self.servers:return
        directory=self.root/world
        require(not any(p.is_symlink() for p in (directory,*directory.parents)),'Unsafe database socket path.',409)
        directory.mkdir(parents=True,exist_ok=True,mode=0o700)
        path=directory/'mysqld.sock';path.unlink(missing_ok=True)
        self.servers[world]=await asyncio.start_unix_server(lambda r,w:self.client(world,r,w),path=str(path),backlog=32)
        path.chmod(0o660)
    async def close(self,world):
        server=self.servers.pop(world,None)
        if server:server.close();await server.wait_closed()
        active=list(self.tasks.get(world,()))
        for task in active:task.cancel()
        if active:await asyncio.gather(*active,return_exceptions=True)
        (self.root/world/'mysqld.sock').unlink(missing_ok=True)
    def ensure(self,world):asyncio.run_coroutine_threadsafe(self.open(world),self.loop).result(10)
    def stop(self,world):asyncio.run_coroutine_threadsafe(self.close(world),self.loop).result(10)

_instances={}
def get(root,config,allowed,allowed_user):
    key=str(root)
    if key not in _instances:_instances[key]=Relay(root,config,allowed,allowed_user)
    return _instances[key]

'use strict';
(()=>{
 const K=window.Worldkeeper,{api,el,dialog,field,appendAction}=K;
 let timer=null,generation=0,uploading=false;
 const button=(text,fn,cls='')=>{const b=el('button',text,cls);b.type='button';b.onclick=fn;return b;};
 const size=n=>(n/1024**3).toFixed(2)+' GiB';
 function leave(){++generation;clearTimeout(timer);}
 async function page(){
  const mine=++generation;clearTimeout(timer);K.title('Export & import');const box=K.content();box.replaceChildren();
  box.append(el('p','Move a complete world between installations or keep a private backup. Stop it before exporting. Imported worlds stay archived until you review fresh CPU, RAM and port allocation.'));
  box.append(el('p','ZIPs contain characters, game passwords and database data. Keep them private. Local console users and sessions are not transferred.'));
  const actions=el('div',undefined,'actions');actions.append(button('Export all worlds',()=>exportWorld()),button('Import world ZIP',importDialog,'primary'));box.append(actions);
  try{
   const value=await api('transfer_list');if(mine!==generation)return;
   if(value.busy)box.append(el('p','A transfer or provisioning job is running. Changes are paused until it finishes.'));
   if(uploading)box.append(el('p','Upload in progress. Keep this browser tab open.'));
   if(!value.entries.length)box.append(el('p','No transfers yet. You can also export a single world from its administration page.'));
   for(const row of value.entries){
    const panel=el('section',undefined,'admin-card');panel.append(el('h2',(row.kind==='export'?'Export':'Import')+' · '+(row.name||new Date(row.created_at*1000).toLocaleString())),el('p',row.state+' · '+row.message));
    if(row.state==='complete'&&row.kind==='export')for(const file of row.exports){const line=el('div',undefined,'row'),text=el('div');text.append(el('strong',file.name),el('small',file.files+' files · '+size(file.bytes)));const a=el('a','Download ZIP','button');a.href='/api/transfer-download/'+row.id+'/'+file.filename;a.download=file.filename;line.append(text,a);panel.append(line);const checks=el('details');checks.append(el('summary','SHA-256'),el('code',file.sha256));panel.append(checks);}
    if(row.state==='review')panel.append(button('Review import',()=>confirmImport(row),'primary'));
    if(row.state==='complete'&&row.kind==='import')panel.append(button('Open imported world',()=>{K.selectView('admin');window.WorldAdmin.open(row.world);}));
    if(row.state!=='running')panel.append(button('Remove transfer files',async()=>{if(!confirm('Delete these export/upload files? Existing worlds remain unchanged. Keep any backup you need elsewhere first.'))return;try{await api('transfer_remove',{id:row.id,confirm:true});await page();}catch(e){K.error(e);}},'danger'));
    box.append(panel);
   }
   if(value.entries.some(r=>r.state==='running'))timer=setTimeout(page,2000);
  }catch(e){K.error(e);}
 }
 async function exportWorld(id){
  if(!confirm('Export '+(id?'this stopped world':'all stopped and archived worlds')+' into private ZIP backups? These include game credentials and player data.'))return;
  try{await api('transfer_export',{...(id?{id}:{}),confirm:true});K.selectView('transfers');}catch(e){K.error(e);}
 }
 function importDialog(){
  if(uploading){K.error('Wait for the current upload to finish.');return;}
  const box=dialog('Import a world export'),input=el('input');input.type='file';input.accept='.zip';input.setAttribute('aria-label','World export ZIP');
  box.append(el('p','Choose a ZIP made by Worldkeeper Export. Checksums and paths are checked before import. It creates a new archived server; existing worlds are never overwritten. Up to 64 GiB of expanded data and 100,000 files per world.'),input);
  const status=el('p');status.setAttribute('role','status');box.append(status);
  const upload=button('Upload and review',async()=>{
   const file=input.files[0];if(!file){status.textContent='Choose a ZIP file.';return;}
   uploading=true;upload.disabled=true;input.disabled=true;
   try{
    const row=await api('transfer_begin',{bytes:file.size});const chunk=4*1024**2;
    for(let offset=0;offset<file.size;offset+=chunk){status.textContent='Uploading '+Math.floor(offset/file.size*100)+'%';await K.transferChunk(row.id,offset,file.slice(offset,offset+chunk));}
    await api('transfer_review',{id:row.id});document.getElementById('dialog').close();K.selectView('transfers');
   }catch(e){status.textContent=e.message;upload.disabled=false;input.disabled=false;}
   finally{uploading=false;}
  },'primary');appendAction(box,upload);
 }
 function confirmImport(row){
  const box=dialog('Review world import'),form=el('form');box.append(el('p',row.files+' verified files · '+row.database+' persistence.'),el('p','Game characters, saves and gameplay settings are restored. Local database credentials are regenerated; public listing and NWSync stay disabled. Historical snapshots remain in the retained source ZIP. Review allocation using Restore server after import.'));
  const name=field(form,'New server name','name',row.name);name.maxLength=64;name.required=true;
  const submit=el('button','Import as archived server','primary');appendAction(form,submit);box.append(form);form.onsubmit=async e=>{e.preventDefault();submit.disabled=true;try{await api('transfer_import',{id:row.id,name:name.value,confirm:true});document.getElementById('dialog').close();await page();}catch(error){submit.disabled=false;K.error(error);}};
 }
 window.WorldTransfers={page,leave,exportWorld,importDialog,dirty:()=>uploading};
})();

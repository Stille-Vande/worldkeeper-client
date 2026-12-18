'use strict';
(()=>{
 const K=window.Worldkeeper,{api,el,field,values,dialog,appendAction}=K;
 let generation=0,changes={},active=null,uploading=false,timer=null,query='',filter='all';
 const roots=['modules','hak','tlk','override','development','database','music','sounds','ambient','portraits','movies'];
 const clientRoots=new Set(['hak','tlk','override','music','sounds','ambient','portraits','movies']);
 const size=n=>n>=1024**3?(n/1024**3).toFixed(2)+' GiB':n>=1024**2?(n/1024**2).toFixed(1)+' MiB':Math.ceil(n/1024)+' KiB';
 const button=(text,action,cls='')=>{const b=el('button',text,cls);b.type='button';b.onclick=action;return b;};
 function dirty(){return uploading||Object.keys(changes).length>0;}
 function leave(){++generation;clearTimeout(timer);changes={};}
 function notice(message){K.error(message);}
 async function page(){
  const mine=++generation;clearTimeout(timer);active=null;changes={};const box=K.content();box.replaceChildren();K.title('My modules');
  box.append(el('p','Import your own PW or adventure. Files stay on this machine and are managed by your local accounts.'));
  box.append(button('Add your module',newImport,'primary'));if(uploading)box.append(el('p','An upload is continuing in this tab. Keep it open until it finishes.'));
  try{const value=await api('local_list');if(mine!==generation)return;
   const tools=el('div',undefined,'toolbar'),search=el('input'),state=el('select');search.type='search';search.placeholder='Search local modules';search.value=query;search.setAttribute('aria-label','Search local modules');state.setAttribute('aria-label','Local module status');for(const [v,t] of [['all','All imports'],['ready','Ready to provision'],['pending','Unfinished imports'],['favorites','Favorites']])state.append(new Option(t,v));state.value=filter;tools.append(search,state);box.append(tools);const list=el('div');box.append(list);
   function render(){list.replaceChildren();const rows=value.entries.filter(r=>r.title.toLowerCase().includes(query.toLowerCase())&&(filter==='all'||filter==='ready'&&r.state==='ready'||filter==='pending'&&r.state!=='ready'||filter==='favorites'&&r.favorite)).sort((a,b)=>a.title.localeCompare(b.title));
    if(!rows.length)list.append(el('p','No matching local modules. Add a .mod with its dependencies or upload a ZIP package.'));
    for(const r of rows){const row=el('div',undefined,'row'),text=el('div');text.append(el('strong',r.title),el('small',r.state.replaceAll('_',' ')+' · '+(r.file_count||0)+' files · '+size(r.bytes||0)));row.append(text,button(r.favorite?'★':'☆',async()=>{try{await api('local_favorite',{id:r.id,saved:!r.favorite});r.favorite=!r.favorite;render();}catch(e){notice(e);}}),button(r.state==='ready'?'View':'Continue',()=>open(r.id)));if(r.state==='ready')row.append(button('Provision',()=>K.deployment('local:'+r.id),'primary'));list.append(row);}
   }search.oninput=()=>{query=search.value;render();};state.onchange=()=>{filter=state.value;render();};render();
  }catch(e){notice(e);}
 }
 function newImport(){
  if(uploading){notice('Wait for the current upload to finish.');return;}
  const box=dialog('Add your module'),form=el('form');field(form,'Module title','title','','text').required=true;box.append(el('p','Use your own module and supporting data files, or a ZIP containing the usual modules/, hak/, tlk/, override/ and database/ folders. Nothing is started automatically.'));appendAction(form,el('button','Choose files','primary'));box.append(form);form.onsubmit=async e=>{e.preventDefault();try{const r=await api('local_create',values(form));document.getElementById('dialog').close();await open(r.id);}catch(error){notice(error);}};
 }
 async function open(key){
  if(Object.keys(changes).length&&!confirm('Discard file-placement changes?'))return;
  changes={};active=key;const mine=++generation;clearTimeout(timer);await renderDetail(key,mine);
 }
 async function renderDetail(key,mine){
  try{const r=await api('local_detail?id='+key);if(mine!==generation)return;const box=K.content();box.replaceChildren();K.title(r.title);
   const toolbar=el('div',undefined,'actions');toolbar.append(button('← My modules',()=>page()));if(r.state==='ready')toolbar.append(button('Provision this module',()=>K.deployment('local:'+key),'primary'));if(r.state!=='processing')toolbar.append(button('Delete local import…',()=>deleteImport(r),'danger'));box.append(toolbar,el('p',r.message));
   if(r.state==='processing'){box.append(el('p','Indexing and checking uploaded files. You can browse other pages while this runs.'));timer=setTimeout(()=>renderDetail(key,mine),1800);return;}
   if(r.state==='ready'){
    box.append(el('p',`${r.file_count} indexed files · Starting module: ${r.module} · ${r.database==='mariadb'?'Private MariaDB · local socket':'Native NWN persistence'}`),el('p','This local source is retained for new instances. Provisioned worlds have their own writable files and player progress. Import a new version separately to keep existing servers unchanged.'));
    const list=el('details');list.append(el('summary','Installed files and player downloads'));for(const f of r.files.filter(f=>f.included))list.append(el('p',f.destination+' · '+f.audience));box.append(list);return;
   }
   const upload=el('section',undefined,'admin-card');upload.append(el('h2','Files for this module'),el('p','Select files or a folder. Individual files may be up to 16 GiB; a complete import may expand to 64 GiB. ZIP packages are inspected before installation. Extract RAR/7z archives first; executable installers and custom NWNX binaries are skipped.'));
   const file=el('input');file.type='file';file.multiple=true;file.setAttribute('aria-label','Module and supporting files');const directory=el('input');directory.type='file';directory.multiple=true;directory.setAttribute('webkitdirectory','');directory.setAttribute('aria-label','Module folder');
   const progress=el('progress');progress.max=100;progress.value=0;progress.hidden=true;const status=el('p');status.setAttribute('role','status');
   const label=el('label');label.append(el('span','Choose module files or ZIP packages'),file);const label2=el('label');label2.append(el('span','Or select a folder'),directory);upload.append(label,label2,progress,status);box.append(upload);
   async function transfer(selected){
    if(uploading){notice('An upload is already in progress.');return;}selected=selected.filter(f=>r.upload_extensions.includes(f.name.split('.').pop().toLowerCase()));if(!selected.length){notice('No supported NWN files were selected.');return;}uploading=true;file.disabled=directory.disabled=true;progress.hidden=false;
    try{const total=selected.reduce((n,f)=>n+f.size,0);let sent=0;
     for(const f of selected){status.textContent='Uploading '+f.name+'…';const ticket=await api('local_upload_begin',{id:key,name:f.webkitRelativePath||f.name,bytes:f.size});let offset=ticket.offset;
      while(offset<f.size){const end=Math.min(f.size,offset+ticket.chunk_bytes);const result=await K.uploadChunk(key,ticket.upload,offset,f.slice(offset,end));sent+=result.offset-offset;offset=result.offset;progress.value=100*sent/total;status.textContent='Uploading '+f.name+' · '+Math.round(progress.value)+'%';}
     }
     status.textContent='Uploads complete. Indexing files…';await api('local_scan',{id:key});uploading=false;if(mine===generation)await renderDetail(key,mine);
    }catch(e){uploading=false;file.disabled=directory.disabled=false;status.textContent=e.message;notice(e);if(mine===generation)await renderDetail(key,mine);}
   }
   file.onchange=()=>transfer([...file.files]);directory.onchange=()=>transfer([...directory.files]);
   if(r.uploads.length){const inputs=el('details');inputs.open=r.state!=='review';inputs.append(el('summary',r.uploads.length+' uploaded source files'));
    for(const u of r.uploads){const row=el('div',undefined,'row'),text=el('div');text.append(el('strong',u.name),el('small',size(u.bytes)+' · '+(u.complete?'Uploaded':'Incomplete')));row.append(text,button('Remove',async()=>{if(confirm('Remove this source from the unfinished import?')){try{await api('local_drop_upload',{id:key,upload:u.id,confirm:true});await open(key);}catch(e){notice(e);}}}));inputs.append(row);}box.append(inputs);
    const scan=button(r.state==='interrupted'||r.state==='failed'?'Retry indexing':'Index uploaded files',async()=>{try{await api('local_scan',{id:key});await open(key);}catch(e){notice(e);}});scan.disabled=r.uploads.some(u=>!u.complete)||uploading;box.append(scan);
   }
   if(r.state==='review')review(box,r);
  }catch(e){notice(e);}
 }
 function review(box,r){
  const panel=el('section',undefined,'admin-card');panel.append(el('h2','Review file placement'));for(const note of r.notes)panel.append(el('p',note));box.append(panel);
  const form=el('form',undefined,'toolbar'),module=field(form,'Starting module','module',r.files.find(f=>f.destination?.startsWith('modules/'))?.destination.slice(8)||'','text',r.files.filter(f=>f.destination?.startsWith('modules/')).map(f=>[f.destination.slice(8),f.destination.slice(8)]));field(form,'Persistence','database','sqlite','text',[['sqlite','Native / NWN SQLite'],['mariadb','Private MariaDB · built in']]);panel.append(form);
  const search=el('input');search.type='search';search.placeholder='Filter filenames or destinations';search.setAttribute('aria-label','Filter imported files');panel.append(search);const wrap=el('div',undefined,'table-wrap'),table=el('table');wrap.append(table);panel.append(wrap);let index=0;const paging=el('div',undefined,'actions'),previous=button('← Previous',()=>{index=Math.max(0,index-1);render();}),count=el('span'),next=button('Next →',()=>{index++;render();});paging.append(previous,count,next);panel.append(paging);
  function chosen(row){return {...row,...changes[row.id]};}
  function edit(row,delta){changes[row.id]={...(changes[row.id]||{}),...delta};}
  function render(){table.replaceChildren();const head=el('thead'),tr=el('tr');for(const text of ['Use','Uploaded file','Install into','Needed by'])tr.append(el('th',text));head.append(tr);table.append(head);const body=el('tbody');table.append(body);const found=r.files.filter(f=>(f.source+' '+(chosen(f).destination||'')).toLowerCase().includes(search.value.toLowerCase()));index=Math.min(index,Math.max(0,Math.ceil(found.length/50)-1));
   for(const source of found.slice(index*50,index*50+50)){const row=chosen(source),tr=el('tr'),use=el('td'),enabled=el('input');enabled.type='checkbox';enabled.checked=row.included;enabled.disabled=row.kind==='reference';enabled.setAttribute('aria-label','Include '+row.source);enabled.onchange=()=>edit(row,{included:enabled.checked});use.append(enabled);const name=el('td');name.append(el('strong',row.source),el('small',size(row.bytes)));
    const dest=el('td'),scope=el('td');if(['reference','settings'].includes(row.kind)){dest.textContent=row.kind==='settings'?'Supported gameplay settings only':'Original upload only';scope.textContent='Not distributed';}
    else{const root=el('select');root.setAttribute('aria-label','Destination for '+row.source);root.append(new Option('Choose destination',''));for(const n of roots)root.append(new Option(n+'/',n));root.value=row.destination?.split('/')[0]||'';const nameInput=el('input');nameInput.value=row.destination?.split('/').pop()||row.source.split('/').pop().toLowerCase();nameInput.setAttribute('aria-label','Installed filename for '+row.source);nameInput.maxLength=150;const audience=el('select');audience.setAttribute('aria-label','Audience for '+row.source);for(const [v,t] of [['server','Server'],['both','Server + players'],['client','Players']])audience.append(new Option(t,v));audience.value=row.audience;
     function update(){const target=root.value?root.value+'/'+nameInput.value:null;edit(row,{destination:target});if(!clientRoots.has(root.value)){audience.value='server';edit(row,{audience:'server'});}audience.disabled=!clientRoots.has(root.value);}
     root.onchange=update;nameInput.onchange=update;audience.onchange=()=>edit(row,{audience:audience.value});audience.disabled=!clientRoots.has(root.value);dest.append(root,nameInput);scope.append(audience);
    }tr.append(use,name,dest,scope);body.append(tr);
   }count.textContent=found.length+' files · Page '+(index+1)+' / '+Math.max(1,Math.ceil(found.length/50));previous.disabled=index===0;next.disabled=(index+1)*50>=found.length;
  }search.oninput=()=>{index=0;render();};render();
  const save=button('Save local module',async()=>{if(!module.value){notice('Choose a starting module.');return;}if(!confirm('Save this local module for provisioning? Only the selected files will be installed; nothing starts now.'))return;save.disabled=true;try{await api('local_finalize',{id:r.id,revision:r.revision,files:changes,...values(form),confirm:true});changes={};await open(r.id);}catch(e){save.disabled=false;notice(e);}},'primary');panel.append(save);
 }
 function deleteImport(r){const box=dialog('Delete local import'),form=el('form');box.append(el('p','This removes the local source entry. Provisioned instances and the central repository are unchanged. Unused cached files can be removed from Downloads.'));const title=field(form,'Type the exact module title','title',''),remove=el('button','Delete local import','danger');remove.disabled=true;title.oninput=()=>remove.disabled=title.value!==r.title;appendAction(form,remove);box.append(form);form.onsubmit=async e=>{e.preventDefault();try{await api('local_remove',{id:r.id,title:title.value,confirm:true});document.getElementById('dialog').close();changes={};await page();}catch(error){notice(error);}};}
 window.WorldLocal={page,open,dirty,leave};
})();

'use strict';
(()=>{
 const K=window.Worldkeeper,{api,el,field,values,dialog,appendAction}=K;
 let generation=0,active=null,uploading=false,paused=false,timer=null,editor=null,query='',filter='all';
 const roots=['modules','hak','tlk','override','development','database','music','sounds','ambient','portraits','movies'];
 const clientRoots=new Set(['hak','tlk','override','music','sounds','ambient','portraits','movies']);
 const size=n=>n>=1024**3?(n/1024**3).toFixed(2)+' GiB':n>=1024**2?(n/1024**2).toFixed(1)+' MiB':Math.ceil(n/1024)+' KiB';
 const button=(text,action,cls='')=>{const b=el('button',text,cls);b.type='button';b.onclick=action;return b;};
 const notice=message=>K.error(message);
 function dirty(){return uploading||!!editor&&editor.changed!==editor.saved;}
 function leave(){++generation;clearTimeout(timer);if(editor)clearTimeout(editor.timer);editor=null;paused=true;}
 function mayLeave(){return !dirty()||confirm('Leave this import? Unsaved choices will be discarded; any upload will pause after its current chunk.');}
 async function page(){
  if(!mayLeave())return;leave();const mine=generation;active=null;const box=K.content();box.replaceChildren();K.title('My modules');
  box.append(el('p','Bring your own adventure or persistent world. Upload its files, check what players need, then save a template for your servers. Everything stays on this host.'),button('Add your module',newImport,'primary'));
  K.catalogControls(box);
  try{const value=await api('local_list');if(mine!==generation)return;
   const tools=el('div',undefined,'toolbar'),search=el('input'),state=el('select');search.type='search';search.placeholder='Search local modules';search.value=query;search.setAttribute('aria-label','Search local modules');state.setAttribute('aria-label','Local module status');for(const [v,t] of [['all','All imports'],['ready','Ready to provision'],['pending','Unfinished imports'],['favorites','Favorites']])state.append(new Option(t,v));state.value=filter;tools.append(search,state);box.append(tools);const list=el('div');box.append(list);
   function render(){list.replaceChildren();const rows=value.entries.filter(r=>r.title.toLowerCase().includes(query.toLowerCase())&&(filter==='all'||filter==='ready'&&r.state==='ready'||filter==='pending'&&r.state!=='ready'||filter==='favorites'&&r.favorite)).sort((a,b)=>a.title.localeCompare(b.title));
    if(!rows.length)list.append(el('p','No matching local modules. Add a .mod with its dependencies or upload a ZIP package.'));
    for(const r of rows){const row=el('div',undefined,'row'),text=el('div');text.append(el('strong',r.title),el('small',r.state.replaceAll('_',' ')+' · '+(r.file_count||0)+' files · '+size(r.bytes||0)));row.append(text,button(r.favorite?'★':'☆',async()=>{try{await api('local_favorite',{id:r.id,saved:!r.favorite});r.favorite=!r.favorite;render();}catch(e){notice(e);}}),button(r.state==='ready'?'View':'Continue',()=>open(r.id)));if(r.state==='ready')row.append(button('Provision',()=>K.deployment('local:'+r.id),'primary'));list.append(row);}
   }search.oninput=()=>{query=search.value;render();};state.onchange=()=>{filter=state.value;render();};render();
  }catch(e){notice(e);}
 }
 function newImport(){
  if(uploading){notice('Pause the current upload before starting another import.');return;}
  const box=dialog('Add your module'),form=el('form');field(form,'Module title','title','','text').required=true;box.append(el('p','Choose the title players know. Upload a .mod and supporting files, a folder, or a ZIP. You will review the contents before anything is provisioned.'));appendAction(form,el('button','Choose files','primary'));box.append(form);form.onsubmit=async e=>{e.preventDefault();try{const r=await api('local_create',values(form));document.getElementById('dialog').close();await open(r.id);}catch(error){notice(error);}};
 }
 async function open(key){if(!mayLeave())return;leave();active=key;await renderDetail(key,generation);}
 async function renderDetail(key,mine){
  try{const r=await api('local_detail?id='+key);if(mine!==generation)return;const box=K.content();box.replaceChildren();K.title(r.title);editor=null;
   const toolbar=el('div',undefined,'actions');toolbar.append(button('← My modules',()=>page()));if(r.state==='ready')toolbar.append(button('Provision this module',()=>K.deployment('local:'+key),'primary'));if(r.state!=='processing')toolbar.append(button('Delete local import…',()=>{if(!uploading)deleteImport(r);},'danger'));box.append(toolbar);
   if(r.state==='processing'){box.append(el('h2','Checking uploaded files'),el('p',r.message),el('p','This continues in the background. You can use other pages and return here.'));timer=setTimeout(()=>renderDetail(key,mine),1800);return;}
   if(r.state==='ready'){
    box.append(el('h2','Template saved'),el('p',`${r.file_count} indexed files · Starting module: ${r.module} · ${r.database==='mariadb'?'Private MariaDB · local socket':'Native NWN persistence'}`),el('p','Provision a server when you are ready. Its settings, plugins, players, saves and backups use the same administration screens as a catalog module.'));
    const list=el('details',undefined,'local-source');list.append(el('summary','Files, original checksums and runtime choices'));for(const f of r.files.filter(f=>f.included))list.append(el('p',f.destination+' · '+f.audience));for(const u of r.uploads)list.append(el('p',u.name+' · SHA-256 '+(u.sha256||'not recorded')));list.append(el('p','NWNX: '+(r.manifest.config?.nwnx_enabled?'enabled · '+(r.manifest.plugins||[]).join(', '):'disabled')),el('p','File checks passed. Startup, player entry and gameplay have not been tested by this import.'));box.append(list);
    for(const w of K.state()?.worlds||[])if(w.edition==='local:'+key){const row=el('div',undefined,'row');row.append(el('strong',w.name),button('Manage',()=>K.manage(w)));box.append(row);}return;
   }
   if(r.state!=='review')box.append(el('h2','1. Upload'),el('p',r.message));
   const uploader=uploadPanel(r,key,mine);if(r.state==='review'){const extra=el('details');extra.append(el('summary','Add missing files or manage uploads'),uploader);box.append(extra);review(box,r,mine);}else box.append(uploader);
  }catch(e){notice(e);}
 }
 function uploadPanel(r,key,mine){
  const panel=el('section',undefined,'admin-card');panel.append(el('p','Files can be up to 16 GiB each; an import can expand to 64 GiB. Extract RAR/7z packages first. Executable installers and custom NWNX binaries are not installed.'));
  const file=el('input');file.type='file';file.multiple=true;file.setAttribute('aria-label','Module and supporting files');const directory=el('input');directory.type='file';directory.multiple=true;directory.setAttribute('webkitdirectory','');directory.setAttribute('aria-label','Module folder');
  const progress=el('progress');progress.max=100;progress.value=0;progress.hidden=true;const status=el('p');status.setAttribute('role','status');const pause=button('Pause upload',()=>{paused=true;pause.disabled=true;status.textContent='Pausing after this chunk…';});pause.hidden=true;
  const label=el('label');label.append(el('span','Choose module files or ZIP packages'),file);const label2=el('label');label2.append(el('span','Or select a folder'),directory);panel.append(label,label2,progress,status,pause);
  async function transfer(selected,resume){
   if(uploading){notice('An upload is already in progress.');return;}
   const rejected=selected.filter(f=>!r.upload_extensions.includes(f.name.split('.').pop().toLowerCase()));selected=selected.filter(f=>!rejected.includes(f));
   if(rejected.length)notice('Not uploaded: '+rejected.slice(0,8).map(f=>f.name).join(', ')+'. Select NWN data files or put supporting documentation in a ZIP.');
   if(!selected.length)return;if(!rejected.length)notice('');uploading=true;paused=false;file.disabled=directory.disabled=true;progress.hidden=false;pause.hidden=false;pause.disabled=false;
   try{if(editor)await editor.flush();if(editor)clearTimeout(editor.timer);editor=null;
    const total=selected.reduce((n,f)=>n+f.size,0);let sent=0;
    for(const f of selected){if(paused)break;const name=resume?.name||f.webkitRelativePath||f.name;
     const previous=resume||r.uploads.find(u=>u.name===name&&u.bytes===f.size);
     const ticket=await api('local_upload_begin',{id:key,name,bytes:f.size,...(previous?{upload:previous.id}:{})});let offset=0;
     while(offset<ticket.offset&&!paused){const end=Math.min(ticket.offset,offset+ticket.chunk_bytes),part=f.slice(offset,end);status.textContent='Verifying received bytes of '+name+' · '+size(end)+' / '+size(ticket.offset);
      if(crypto.subtle){const digest=[...new Uint8Array(await crypto.subtle.digest('SHA-256',await part.arrayBuffer()))].map(n=>n.toString(16).padStart(2,'0')).join('');await api('local_upload_check',{id:key,upload:ticket.upload,offset,bytes:end-offset,sha256:digest});}
      else await K.uploadChunk(key,ticket.upload,offset,part);
      sent+=end-offset;offset=end;progress.value=total?100*sent/total:100;
     }
     while(offset<f.size&&!paused){const end=Math.min(f.size,offset+ticket.chunk_bytes);let result;
      for(let attempt=0;;attempt++){try{result=await K.uploadChunk(key,ticket.upload,offset,f.slice(offset,end));break;}catch(e){if(paused||attempt>=2||e.status&&e.status<500)throw e;status.textContent='Connection interrupted. Retrying the same chunk…';await new Promise(resolve=>setTimeout(resolve,1000*(attempt+1)));}}
      sent+=result.offset-offset;offset=result.offset;progress.value=total?100*sent/total:100;status.textContent='Uploading '+name+' · '+Math.round(progress.value)+'%';
     }
    }
    if(!paused){const current=await api('local_detail?id='+key);if(current.uploads.every(u=>u.complete)){status.textContent='Uploads complete. Checking files…';await api('local_scan',{id:key});}}
   }catch(e){notice(e);}
   finally{uploading=false;file.disabled=directory.disabled=false;pause.hidden=true;if(mine===generation)await renderDetail(key,mine);}
  }
  file.onchange=()=>transfer([...file.files]);directory.onchange=()=>transfer([...directory.files]);
  if(r.uploads.length){const inputs=el('details');inputs.open=r.state!=='review';inputs.append(el('summary',r.uploads.length+' source files'));
   for(const u of r.uploads){const row=el('div',undefined,'row'),text=el('div');text.append(el('strong',u.name),el('small',size(u.offset??(u.complete?u.bytes:0))+' / '+size(u.bytes)+' · '+(u.complete?'Uploaded':'Paused · reselect the same file to resume')));row.append(text);
    if(!u.complete){const pick=el('input');pick.type='file';pick.hidden=true;pick.onchange=()=>{if(pick.files[0])transfer([pick.files[0]],u);};row.append(pick,button('Resume',()=>pick.click()));}
    row.append(button('Remove',async()=>{if(uploading)return;if(confirm('Remove this source from the unfinished import?'))try{if(editor)await editor.flush();await api('local_drop_upload',{id:key,upload:u.id,confirm:true});await open(key);}catch(e){notice(e);}}));inputs.append(row);
   }panel.append(inputs);
   const scan=button(r.state==='interrupted'||r.state==='failed'?'Retry indexing':'Check uploaded files',async()=>{if(uploading)return;try{if(editor)await editor.flush();await api('local_scan',{id:key});await open(key);}catch(e){notice(e);}});scan.disabled=r.uploads.some(u=>!u.complete);panel.append(scan);
  }return panel;
 }
 function review(box,r,mine){
  const modules=()=>r.files.map(f=>({...f,...ctx.draft.files[f.id]})).filter(f=>f.included&&f.destination?.startsWith('modules/')&&f.audience==='server');
  const ctx={changed:0,saved:0,queue:Promise.resolve(),timer:null,revision:r.revision,draft:{files:{},module:r.files.find(f=>f.destination?.startsWith('modules/'))?.destination.slice(8)||'',database:'sqlite',nwnx_enabled:true,plugins:['Administration','Util','ServerLogRedirector'],step:'files',...r.draft}};editor=ctx;
  const panel=el('section',undefined,'admin-card local-import'),steps=el('div',undefined,'actions local-steps'),status=el('p','Choices saved on this host.','muted'),body=el('div');status.setAttribute('role','status');panel.append(steps,status,body);box.append(panel);
  async function save(){clearTimeout(ctx.timer);const operation=ctx.queue.catch(()=>{}).then(async()=>{if(ctx.saved===ctx.changed)return;const revision=ctx.changed,draft=JSON.parse(JSON.stringify(ctx.draft));status.textContent='Saving choices…';const v=await api('local_draft',{id:r.id,revision:ctx.revision,draft});ctx.revision=v.revision;ctx.saved=revision;status.textContent=ctx.saved===ctx.changed?'Choices saved on this host.':'More changes to save…';});ctx.queue=operation;return operation;}
  ctx.flush=async()=>{do{await save();}while(ctx.saved!==ctx.changed);};
  function edit(delta){Object.assign(ctx.draft,delta);ctx.changed++;status.textContent='Unsaved choices';clearTimeout(ctx.timer);ctx.timer=setTimeout(()=>ctx.flush().then(()=>{if(ctx.draft.step==='files')showCheck();}).catch(notice),650);}
  async function step(value){try{edit({step:value});await ctx.flush();if(mine===generation)draw();}catch(e){notice(e);}}
  let check=null,checkGeneration=0;
  async function report(){await ctx.flush();return api('local_preview',{id:r.id,revision:ctx.revision,...ctx.draft});}
  async function showCheck(){const seq=++checkGeneration,target=check;if(!target)return;try{const v=await report();if(seq!==checkGeneration||!target.isConnected||mine!==generation)return;checks(target,v);}catch(e){if(target.isConnected)target.replaceChildren(el('p',e.message,'error'));}}
  function checks(target,v){target.replaceChildren(el('h3','Required HAKs and TLK'));
   if(!v.dependencies.length)target.append(el('p','No HAK or TLK requirements declared by the included modules.'));
   for(const d of v.dependencies){const row=el('div',undefined,'row');row.append(el('strong',d.path),el('span',(d.server?'✓ Server':'Missing on server')+' · '+(d.client?'✓ Players':'Missing for players'),d.ready?'':'error'));target.append(row);}
   for(const c of v.conflicts)target.append(el('p','Filename conflict: '+c.path+' — '+c.sources.join(', '),'error'));
   for(const text of v.blockers)target.append(el('p',text,'error'));
   if(v.case_adjustments.length){const details=el('details');details.append(el('summary',v.case_adjustments.length+' filenames normalized to lowercase'));for(const c of v.case_adjustments)details.append(el('p',c.source+' → '+c.destination));details.append(el('p','Only deployment filenames change. Original source bytes are retained.'));target.append(details);}
  }
  function draw(){++checkGeneration;check=null;steps.replaceChildren();body.replaceChildren();for(const [v,label] of [['files','2. Check files'],['setup','3. Server setup'],['review','4. Review']]){const b=button(label,()=>step(v),v===ctx.draft.step?'primary':'');if(v===ctx.draft.step)b.setAttribute('aria-current','step');steps.append(b);}
   if(ctx.draft.step==='files'){
    check=el('section');body.append(check);showCheck();const details=el('details');details.append(el('summary','File placement · '+r.files.length+' indexed files'));body.append(details);fileTable(details,r,ctx,edit);for(const note of r.notes)body.append(el('p',note,'muted'));body.append(button('Continue to server setup',()=>step('setup'),'primary'));
   }else if(ctx.draft.step==='setup'){
    const form=el('div',undefined,'settings-grid'),module=field(form,'Starting module','module',ctx.draft.module,'text',modules().map(f=>[f.destination.slice(8),f.destination.slice(8)])),database=field(form,'Persistence','database',ctx.draft.database,'text',[['sqlite','Native / NWN SQLite'],['mariadb','Private MariaDB · built in']]),nwnx=field(form,'Enable NWNX','nwnx_enabled',ctx.draft.nwnx_enabled,'checkbox');body.append(form,el('p','Choose the persistence your module already uses. MariaDB creates a private, empty database and enables the SQL plugin. Scripts must use that connection; uploaded SQL files are kept as reference and are not executed.'));
    module.onchange=()=>edit({module:module.value});database.onchange=()=>{const delta={database:database.value};if(database.value==='mariadb'){delta.nwnx_enabled=true;delta.plugins=[...new Set([...ctx.draft.plugins,'SQL','ServerLogRedirector'])];}edit(delta);draw();};nwnx.disabled=ctx.draft.database==='mariadb';nwnx.onchange=()=>{edit({nwnx_enabled:nwnx.checked});draw();};
    const plugins=el('details');plugins.append(el('summary','Official NWNX plugins · '+(ctx.draft.nwnx_enabled?ctx.draft.plugins.length+' selected':'disabled')));plugins.append(el('p','Enable only plugins your scripts need. ServerLogRedirector preserves the launcher’s logging default. Disabling NWNX also disables administration features that require its plugins.'));
    for(const p of r.plugin_catalog||[]){const row=el('div',undefined,'plugin-row'),label=el('label'),input=el('input');input.type='checkbox';input.checked=ctx.draft.plugins.includes(p.name);input.disabled=!ctx.draft.nwnx_enabled||p.name==='ServerLogRedirector'||p.name==='SQL'&&ctx.draft.database==='mariadb';input.setAttribute('aria-label','Plugin '+p.name);const text=el('span');text.append(el('strong',p.name),el('small',p.description||p.summary||''));label.append(input,text);row.append(label);const url=p.docs_url||p.url||p.documentation_url;if(url&&url.startsWith('https://')){const a=el('a','About');a.href=url;a.target='_blank';a.rel='noopener';row.append(a);}input.onchange=()=>edit({plugins:input.checked?[...ctx.draft.plugins,p.name]:ctx.draft.plugins.filter(n=>n!==p.name)});plugins.append(row);}body.append(plugins,button('Review template',()=>step('review'),'primary'));
   }else{
    body.append(el('h2','Review your template'));const result=el('div');body.append(result);check=el('div');body.append(check);const saveButton=button('Save local module',async()=>{saveButton.disabled=true;try{await ctx.flush();await api('local_finalize',{id:r.id,revision:ctx.revision,...ctx.draft,confirm:true});editor=null;await open(r.id);}catch(e){saveButton.disabled=false;notice(e);}},'primary');saveButton.disabled=true;body.append(saveButton);
    report().then(v=>{if(mine!==generation||!result.isConnected)return;checks(check,v);result.append(el('p',r.uploads.length+' originals retained · '+v.server_files+' server files · '+v.player_files+' player files'),el('p','Starting module: '+ctx.draft.module+' · '+(ctx.draft.database==='mariadb'?'Private MariaDB':'Native persistence')+' · NWNX '+(ctx.draft.nwnx_enabled?'enabled':'disabled')),el('p','File checks: '+(v.ready?'passed':'needs attention')+'. Provisioning, startup, player entry and gameplay: not tested.'),el('p','Saving creates a reusable local template. Provisioning and starting the game are separate steps.'));saveButton.disabled=!v.ready;}).catch(notice);
   }
  }
  draw();
 }
 function fileTable(panel,r,ctx,edit){
  const search=el('input');search.type='search';search.placeholder='Filter filenames or destinations';search.setAttribute('aria-label','Filter imported files');panel.append(search);const wrap=el('div',undefined,'table-wrap'),table=el('table');wrap.append(table);panel.append(wrap);let index=0;const paging=el('div',undefined,'actions'),previous=button('← Previous',()=>{index=Math.max(0,index-1);render();}),count=el('span'),next=button('Next →',()=>{index++;render();});paging.append(previous,count,next);panel.append(paging);
  const chosen=row=>({...row,...ctx.draft.files[row.id]});function change(row,delta){edit({files:{...ctx.draft.files,[row.id]:{...ctx.draft.files[row.id],...delta}}});}
  function render(){table.replaceChildren();const head=el('thead'),tr=el('tr');for(const text of ['Use','Uploaded file','Install into','Needed by'])tr.append(el('th',text));head.append(tr);table.append(head);const body=el('tbody');table.append(body);const found=r.files.filter(f=>(f.source+' '+(chosen(f).destination||'')).toLowerCase().includes(search.value.toLowerCase()));index=Math.min(index,Math.max(0,Math.ceil(found.length/50)-1));
   for(const source of found.slice(index*50,index*50+50)){const row=chosen(source),tr=el('tr'),use=el('td'),enabled=el('input');enabled.type='checkbox';enabled.checked=row.included;enabled.disabled=row.kind==='reference';enabled.setAttribute('aria-label','Include '+row.source);enabled.onchange=()=>change(row,{included:enabled.checked});use.append(enabled);const name=el('td');name.append(el('strong',row.source),el('small',size(row.bytes)));
    const dest=el('td'),scope=el('td');if(['reference','settings'].includes(row.kind)){dest.textContent=row.kind==='settings'?'Supported gameplay settings only':'Original upload only';scope.textContent='Not distributed';}
    else{const root=el('select');root.setAttribute('aria-label','Destination for '+row.source);root.append(new Option('Choose destination',''));for(const n of roots)root.append(new Option(n+'/',n));root.value=row.destination?.split('/')[0]||'';const nameInput=el('input');nameInput.value=row.destination?.split('/').pop()||row.source.split('/').pop().toLowerCase();nameInput.setAttribute('aria-label','Installed filename for '+row.source);nameInput.maxLength=150;const audience=el('select');audience.setAttribute('aria-label','Audience for '+row.source);for(const [v,t] of [['server','Server'],['both','Server + players'],['client','Players']])audience.append(new Option(t,v));audience.value=row.audience;
     function update(){const delta={destination:root.value?root.value+'/'+nameInput.value:null};if(!clientRoots.has(root.value)){audience.value='server';delta.audience='server';}audience.disabled=!clientRoots.has(root.value);change(row,delta);}
     root.onchange=update;nameInput.onchange=update;audience.onchange=()=>change(row,{audience:audience.value});audience.disabled=!clientRoots.has(root.value);dest.append(root,nameInput);scope.append(audience);
    }tr.append(use,name,dest,scope);body.append(tr);
   }count.textContent=found.length+' files · Page '+(index+1)+' / '+Math.max(1,Math.ceil(found.length/50));previous.disabled=index===0;next.disabled=(index+1)*50>=found.length;
  }search.oninput=()=>{index=0;render();};render();
 }
 function deleteImport(r){const box=dialog('Delete local import'),form=el('form');box.append(el('p','This removes the local source entry. Provisioned instances are unchanged. Unused cached files can be removed from Downloads.'));const title=field(form,'Type the exact module title','title',''),remove=el('button','Delete local import','danger');remove.disabled=true;title.oninput=()=>remove.disabled=title.value!==r.title;appendAction(form,remove);box.append(form);form.onsubmit=async e=>{e.preventDefault();try{if(editor)await editor.flush();await api('local_remove',{id:r.id,title:title.value,confirm:true});document.getElementById('dialog').close();editor=null;await page();}catch(error){notice(error);}};}
 window.WorldLocal={page,open,dirty,leave};
})();

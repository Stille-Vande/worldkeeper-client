'use strict';
(()=>{
 const K=window.Worldkeeper,{api,el,dialog}=K;let timer=null,generation=0;
 const link=(label,url)=>{const a=el('a',label);a.href=url;a.target='_blank';a.rel='noopener';return a;};
 function leave(){generation++;clearTimeout(timer);timer=null;}
 async function page(){
  leave();const mine=generation,box=K.content();box.replaceChildren();const panel=el('section',undefined,'card'),status=el('div'),progress=el('div');progress.setAttribute('role','status');progress.setAttribute('aria-live','polite');
  const check=el('button','Check for updates');check.onclick=()=>load(true);panel.append(el('h2','Worldkeeper client'),check,status,progress);box.append(panel);K.catalogControls(box);
  const source=el('section',undefined,'card');source.append(el('h2','Source & license'),el('p','Worldkeeper is licensed under GPLv3. Published release packages contain the client source and license notices. Community content retains its own licenses.'));
  const links=el('div',undefined,'actions');links.append(link('GitHub source','https://github.com/Stille-Vande/worldkeeper-client'),link('Releases & checksums','https://github.com/Stille-Vande/worldkeeper-client/releases'),link('GPLv3 license','https://github.com/Stille-Vande/worldkeeper-client/blob/main/LICENSE'));source.append(links);box.append(source);
  function showJob(v){
   progress.replaceChildren();if(!v.job)return;
   progress.append(el('h3','Update '+v.job.version),el('p',v.job.state.replaceAll('_',' ')+' · '+v.job.message));
   if(v.active){check.disabled=true;timer=setTimeout(poll,3000);}
   else if(v.job.state==='complete'){const reload=el('button','Reload updated console');reload.onclick=()=>location.reload();progress.append(reload);}
   else if(v.job.state==='recovery_required')progress.append(el('p','Host recovery is required before making further changes. Preserve the backups and private updater log.','error'));
  }
  async function poll(){
   if(mine!==generation)return;
   try{const v=await api('update_status');if(mine!==generation)return;showJob(v);if(!v.active)await load(false);}
   catch{if(mine!==generation)return;progress.replaceChildren(el('h3','Update in progress'),el('p','Management services are restarting. Waiting to reconnect…'));timer=setTimeout(poll,3000);}
  }
  async function install(v){
   const review=dialog('Install Worldkeeper '+v.latest);review.append(el('p','This installs the published GitHub release, builds its images, and briefly stops administration and the local database. Your worlds, accounts, settings and saves are retained; worlds stay stopped. A private management/database recovery snapshot is created before applying the update.'),el('p','Keep the host running and this installation’s data available. If installation fails, the updater attempts to restore the previous management services and database. Recovery snapshots do not replace separate world backups.'),el('p','Release SHA-256: '+v.artifact.sha256));
   const confirm=el('button','Install update','primary');review.append(confirm);confirm.onclick=async()=>{confirm.disabled=true;try{const job=await api('update_install',{confirm:true,version:v.latest,sha256:v.artifact.sha256});document.getElementById('dialog').close();status.replaceChildren(el('p','Update approved. Progress will reconnect after the console restarts.'));showJob(job);}catch(e){confirm.disabled=false;K.error(e);}};
  }
  async function load(force){
   clearTimeout(timer);check.disabled=true;
   try{
    const v=await api('updates'+(force?'?force=true':''));if(mine!==generation)return;
    status.replaceChildren(el('p','Installed: '+v.installed+(v.latest?' · Latest: '+v.latest:'')),el('p',v.error||(v.available?'An update is available.':v.checked_at?'No newer release was found at the last check.':'Updates have not been checked. Use Check for updates to contact GitHub.'),v.error?'error':undefined));
    if(v.checked_at)status.append(el('p','Last checked: '+new Date(v.checked_at*1000).toLocaleString()));
    const provenance=v.provenance||{status:'UNKNOWN'},integrity=el('details');
    integrity.append(el('summary','Installation details · '+provenance.status));
    integrity.append(el('p',provenance.message||provenance.method||'No release verification record is available.'));
    for(const [label,key] of [['Source commit','commit'],['Release archive SHA-256','archive_sha256'],['Installed at','installed_at']])if(provenance[key])integrity.append(el('p',label+': '+provenance[key]));
    integrity.append(el('p','The worker and temporary updater control Docker and have host-administrator authority.'),el('p','Release verification checks the installed archive. It does not scan current application files, the host, or community modules.'));
    if(v.job?.recovery_snapshot){const backup=v.job.recovery_snapshot;integrity.append(el('p','Last update snapshot: '+(backup.verified?'content and ownership verified':'created')+'. Restoration '+(backup.restored_at?'completed '+new Date(backup.restored_at*1000).toLocaleString():'has not been tested for this snapshot')+'.'));}
    status.append(integrity);
    if(v.notes?.length){const list=el('ul');for(const note of v.notes)list.append(el('li',note));status.append(list);}
    for(const reason of v.blockers||[])status.append(el('p',reason));
    if(v.available&&K.can('host.update_install')){const button=el('button','Review update','primary');button.disabled=!!v.error||v.active||(v.blockers||[]).length>0||!v.artifact||v.job?.state==='recovery_required';button.onclick=()=>install(v);status.append(button);}
    else if(v.available)status.append(el('p','A local administrator with update-installation permission must apply this release.'));
    status.append(el('p','Updates require your approval. Only published releases from the Worldkeeper repository are accepted. Stop all worlds and finish other jobs first.'));
    check.disabled=!!v.active;showJob(v);
   }catch(e){if(mine===generation){status.replaceChildren(el('p',e.message,'error'));check.disabled=false;}}
  }
  await load(false);
 }
 window.WorldUpdates={page,leave};
})();

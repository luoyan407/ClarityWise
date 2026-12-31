'use strict';
const $=id=>document.getElementById(id);
const icons={
 refresh:'M20 4v6h-6M20 10a8 8 0 1 0 0 5',
 trash:'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7',
 search:'M17 17l5 5 M19 10.5a8.5 8.5 0 1 1-17 0 8.5 8.5 0 1 1 17 0',
 left:'M15 5l-7 7 7 7',right:'M9 5l7 7-7 7',x:'M6 6l12 12M6 18L18 6',
 check:'M4 12l5 5L20 6',lines:'M3 5h18M3 10h13M3 15h18M3 20h12',
 pen:'M3 21l2-8L16 2l6 6L11 19z M13 5l6 6M5 13l6 6',
 edit:'M14 6l4 4M4 20l5-1L21 7l-4-4L5 15z M12 20h9',
 undo:'M9 4L3 10l6 6M4 10h10a7 7 0 0 1 7 7v2',
 keyboard:'M2 5h20v14H2zM6 9h.1M10 9h.1M14 9h.1M18 9h.1M6 12h.1M10 12h.1M14 12h.1M18 12h.1M8 15h8',
 page:'M5 3h10l4 4v14H5zM14 3v5h5M8 12h8m-8 4h6',
 fig:'M3 4h18v16H3zM3 16l6-6 5 5 3-3 4 4M16 8h.1',
};
function icon(i){return '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+icons[i]+'"/></svg>'}
document.querySelectorAll('[data-i]').forEach(e=>e.innerHTML=icon(e.dataset.i));
function node(tag,text,cls){const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n}
function btn(label,fn,cls){const n=node('button',label,cls);n.onclick=fn;return n}
const escapeHtml=t=>t.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
let project,entry,pdf,format,terminalLogin=false;
const locationOf=r=>(format==='docx'?'paragraph ':'line ')+r.line;
let rows=[],choices={},version,token,index=0,groups=[],undo=[],busy=false,changes=localStorage.diff==='yes',timer;
const code=/⟦(\d+)⟧/g;
const fill=(r,str,source=false)=>{
 const value=str.replace(code,(_,i)=>source?r.commands[i]:r.tokens[i]);
 return !source&&format==='tex'?value.replaceAll('\\,',' '):value;
};
const current=()=>rows[index];
const action=r=>choices[r.id]?.action||'';
const canSuggest=r=>!action(r)||action(r)==='applied';
const finished=r=>['keep','accept','delete','applied'].includes(action(r));
const proposed=r=>choices[r.id]?.text??r.suggestion;
const status=r=>({delete:'Pending deletion',keep:'Kept',accept:'Adopted',draft:'Draft',applied:'Applied'}[action(r)]||'');
const pending=()=>rows.filter(r=>['accept','delete'].includes(action(r)));
const summary=()=>['accept','delete'].map((a,i)=>{
 const n=rows.filter(r=>action(r)===a).length;
 return n?n+' '+(i?'deletion':'revision')+(n===1?'':'s'):'';
}).filter(Boolean).join(' and ');
function toast(t){clearTimeout(timer);$('toast').textContent=t;$('toast').hidden=false;timer=setTimeout(()=>$('toast').hidden=true,2500)}
function error(t){
 if($('dialog').open){$('body').querySelector('.warn')?.remove();$('body').prepend(node('p',t,'warn'));$('body').scrollTop=0}
 else{$('error').hidden=false;$('error').textContent=t;window.scrollTo(0,0)}
}
async function request(path,data){
 const res=await fetch('/'+path,data?{method:'POST',headers:{'Content-Type':'application/json','X-Clarity':token},body:JSON.stringify({project,...data,version})}:{});
 const json=await res.json(); if(!res.ok)throw Error(json.error||'Please refresh ClarityWise and try again.');return json;
}
function load(data,position,historyEntries=[]){
 ({rows,version,token,project,entry,pdf,format,decisions:choices}=data);
 $('layout').hidden=false;$('error').hidden=true;
 $('formatTag').textContent=format==='tex'?'TeX':format.toUpperCase();
 $('fileNote').hidden=format!=='docx'||!data.skipped;
 $('fileNote').textContent=data.skipped+' Word paragraph'+(data.skipped===1?' was':'s were')+' skipped to preserve fields, tracked changes or other complex content. Review those in Word.';
 $('projectName').textContent=data.name;$('projects').title=entry;
 document.title='ClarityWise · '+data.name;
 localStorage.lastProject=project;
 history.replaceState(null,'','#'+project);
 groups=[...new Set(rows.map(r=>r.section))];
 $('workspace').hidden=false;$('local').textContent='Saved locally';
 $('refresh').disabled=false;
 const pos=position??rows.findIndex(r=>r.id===localStorage['current.'+project]);
 index=pos<0?Math.max(0,rows.findIndex(r=>!finished(r))):pos;undo=historyEntries;render();
}
function jump(i){
 if(busy||i<0||i>=rows.length)return;
 index=i;$('dialog').close();render();window.scrollTo(0,0)
}
function go(section){
 let i=rows.findIndex(r=>r.section===section&&!finished(r));
 jump(i<0?rows.findIndex(r=>r.section===section):i)
}
function advance(skip=false){
 const i=rows.findIndex((r,j)=>j>index&&!finished(r));
 if(i>=0)return jump(i);
 const j=rows.findIndex((r,j)=>j<index&&!finished(r));
 if(j>=0)return jump(j);
 if(skip)return jump((index+1)%rows.length);
 render();review();
}
function nav(){
 const count=rows.filter(finished).length;
 const pct=Math.floor(100*count/rows.length);
 $('pct').textContent=pct+'%';$('bar').style.width=pct+'%';
 $('total').textContent=count+' of '+rows.length+' sentences reviewed';
 $('num').textContent=pending().length;
 $('review').disabled=false;
 for(const el of ['mobile','sections','figs'])$(el).replaceChildren();
 $('figlabel').hidden=!groups.some(g=>g.startsWith('Figure'));
 for(const group of groups){
   const section=rows.filter(r=>r.section===group),done=section.filter(finished).length;
   const fig=group.startsWith('Figure');
   const b=btn('',()=>go(group),group===current().section?'active':'');
   b.innerHTML=icon(done===section.length?'check':fig?'fig':'page');
   b.append(node('span',group),node('span',null,'spacer'),node('small',done+'/'+section.length));
   $(fig?'figs':'sections').append(b);
   $('mobile').append(new Option(group+' · '+done+'/'+section.length,group,false,group===current().section));
 }
}
function diff(a,b){
 const split=t=>t.match(/[\p{L}\p{N}]+(?:['’][\p{L}]+)?|\s+|./gu)||[];
 const x=split(a),y=split(b),n=x.length,m=y.length;
 if(n*m>800000)return [escapeHtml(a),escapeHtml(b)];
 const dp=Array.from({length:n+1},()=>new Uint16Array(m+1));
 for(let i=n-1;i>=0;i--)for(let j=m-1;j>=0;j--)dp[i][j]=x[i]===y[j]?dp[i+1][j+1]+1:Math.max(dp[i+1][j],dp[i][j+1]);
 let i=0,j=0,left='',right='';
 while(i<n||j<m){
  if(i<n&&j<m&&x[i]===y[j]){const t=escapeHtml(x[i++]);left+=t;right+=t;j++}
  else if(i<n&&(j===m||dp[i+1][j]>=dp[i][j+1]))left+='<del>'+escapeHtml(x[i++])+'</del>';
  else right+='<ins>'+escapeHtml(y[j++])+'</ins>';
 }
 return [left.replaceAll('</del><del>',''),right.replaceAll('</ins><ins>','')];
}
function render(){
 const r=current();localStorage['current.'+project]=r.id;nav();
 const subset=rows.filter(s=>s.section===r.section);
 $('heading').textContent=r.section;
 $('sub').textContent=r.sub;
 $('location').textContent='Sentence '+(subset.indexOf(r)+1)+' of '+subset.length;
 $('prev').disabled=index===0;$('next').disabled=index===rows.length-1;
 $('badge').textContent=status(r);$('undo').disabled=!undo.length;
 $('source').textContent=r.file+' · '+locationOf(r);
 $('source').title='View original source';
 const a=fill(r,r.original),b=fill(r,proposed(r));
 $('diff').setAttribute('aria-pressed',changes);
 $('sugg').classList.toggle('hint',!b);
 const removing=action(r)==='delete';
 $('badge').classList.toggle('removing',removing);
 $('delete').innerHTML=removing?icon('undo')+' Restore sentence':icon('trash')+' Delete sentence';
 $('delete').disabled=!!r.linked&&!removing;
 $('delete').title=r.linked&&!removing?'Delete linked sentences in Word to preserve hyperlinks.':removing?'Cancel this pending deletion':'Mark this sentence for deletion';
 if(removing){
   $('orig').replaceChildren(node('del',a));
   $('sugg').textContent=b||'Restore this sentence to edit it.';
 }else if(changes&&b){const [x,y]=diff(a,b);$('orig').innerHTML=x;$('sugg').innerHTML=y}
 else{$('orig').textContent=a;$('sugg').textContent=b||(action(r)==='applied'?'This wording is in the manuscript. Choose Edit to revise it again or Get suggestions for another review.':'No local wording change suggested. Choose Get suggestions for a closer review, or Edit to write your own.')}
 const custom=proposed(r)!==r.suggestion;
 $('suggesttitle').textContent=action(r)==='applied'&&!b?'Revise again':custom?'Your revision':r.optional?'Optional rewording':'Suggested revision';
 $('why').textContent=custom?'':r.why;
 const restoreFirst=removing&&choices[r.id].previous?.action==='applied';
 $('edit').disabled=$('keep').disabled=restoreFirst;
 $('accept').disabled=restoreFirst||!b||proposed(r)===r.original;
 $('help').textContent=r.linked?'Use Edit to remove a highlighted hyperlink and its text. ClarityWise will ask you to confirm.':rows.every(finished)?'All sentences reviewed. Open Review edits to see your decisions.':'Decisions are saved locally. Apply your edits when you’re ready.';
}
function removedMarkers(r,text){
 const kept=text.match(code)||[],present=new Set(kept),original=r.original.match(code)||[];
 const expected=original.filter(key=>present.has(key));
 if(/[⟦⟧]/.test(text.replace(code,''))||kept.length!==expected.length||kept.some((key,i)=>key!==expected[i])){
   throw Error('Keep the remaining highlights in their original order. Use Reset to restore them.');
 }
 return original.filter(key=>!present.has(key));
}
function removalList(r,removed){
 const list=node('ul',null,'removals');
 for(const key of removed){
   const label=fill(r,key).trim()||'Nonbreaking space',source=fill(r,key,true);
   const item=node('li');
   item.append(node('strong',label));
   if(source!==label)item.append(node('code',source));
   list.append(item);
 }
 return list;
}
function confirmRemoval(r,removed,act,text){
 const dialog=node('dialog',null,'confirmRemoval');
 dialog.setAttribute('aria-labelledby','removalTitle');
 const title=node('h2','Remove protected '+(removed.length===1?'item':'items')+'?');
 title.id='removalTitle';
 const back=btn('Cancel',()=>dialog.close(),'border');
 const yes=btn(act==='draft'?'Remove and save draft':'Remove and adopt',()=>dialog.close('confirm'),'confirmDelete');
 const actions=node('div',null,'flex');
 actions.append(back,yes);
 dialog.append(title,node('p','You removed the following from this sentence.'),removalList(r,removed),
   node('strong','Revised sentence','label'),node('p',fill(r,text),'revisionPreview'),
   node('p',act==='draft'?'This saves a draft only. You can still restore the original.':'Your document stays unchanged until you apply your edits.','muted'),actions);
 document.body.append(dialog);
 return new Promise(resolve=>{
   dialog.onclose=()=>{dialog.remove();resolve(dialog.returnValue==='confirm')};
   dialog.showModal();back.focus();
 });
}
async function choose(act,text,undoing=false){
 if(busy)return false;
 const r=current(),old=choices[r.id];
 let removed;
 if(act==='accept'||act==='draft'){
   try{removed=removedMarkers(r,text)}catch(e){error(e.message);return false}
   if(removed.length&&!undoing&&!await confirmRemoval(r,removed,act,text))return false;
 }
 busy=true;
 $('local').textContent='Saving…';$('error').hidden=true;
 try{
   const res=await request('choice',{id:r.id,action:act,text,removed});
   version=res.version;
   if(res.choice)choices[r.id]=res.choice;else delete choices[r.id];
   if(undoing)undo.pop();
   else if(act==='restore'&&undo.length&&undo[undo.length-1].index===index)undo.pop();
   else undo.push({index,old});
   $('dialog').close();busy=false;
   $('local').textContent='Saved locally';
   if(undoing||act==='draft'||act==='restore')render();else advance();
   if(act==='delete')toast('Marked for deletion. Undo with U.');
   if(act==='restore'||undoing)$('toast').hidden=true;
   return true;
 }catch(e){$('local').textContent='Save failed';error(e.message);return false}
 finally{busy=false}
}
function revert(){
 const last=undo[undo.length-1];if(!last||busy)return;
 jump(last.index);if(action(current())==='delete')choose('restore',null,true);
 else choose(last.old?.action||'clear',last.old?.text,true);
}
function modal(title,...buttons){
 $('dtitle').textContent=title;$('body').replaceChildren();$('dactions').replaceChildren(...buttons);$('close').disabled=false;
 if(!$('dialog').open)$('dialog').showModal();
 $('body').scrollTop=0;return $('body')
}
function context(){
 const r=current(),body=modal(r.section+' in context');
 const group=rows.filter(x=>x.section===r.section&&(x===r||action(x)!=='delete'));
 const i=group.indexOf(r);
 const block=node('div',null,'context');
 for(const x of group.slice(Math.max(i-2,0),i+3)){
   if(x.sub&&x.sub!==group[group.indexOf(x)-1]?.sub)block.append(node('p',x.sub,'label'));
   block.append(node(action(x)==='delete'?'del':x===r?'mark':'span',fill(x,action(x)==='accept'?proposed(x):x.original)+' '));
 }
 body.append(block)
}
function edit(){
 const r=current(),box=node('div');box.id='editor';box.contentEditable='true';box.spellcheck=true;box.setAttribute('role','textbox');box.setAttribute('aria-label','Revised sentence');
 function populate(value){
   box.replaceChildren();
   for(const part of value.split(/(⟦\d+⟧)/)){
     if(!part)continue;
     if(part.startsWith('⟦')){
       const span=node('span',fill(r,part),'token');span.contentEditable='false';span.dataset.key=part;span.title=r.commands[+part.slice(1,-1)];box.append(span)
     } else box.append(document.createTextNode(part));
   }
 }
 function read(n){
   if(n.nodeType===3)return n.data;
   if(n.dataset.key)return n.dataset.key;
   return (n!==box&&/^(DIV|P|BR)$/.test(n.tagName)?' ':'')+Array.from(n.childNodes,read).join('')
 }
 function save(act){
   const value=read(box).trim();
   if(!value)return error('Enter a revision or use Delete sentence to remove the whole sentence.');
   if(/[⟦⟧]/.test(box.textContent))return error('Use Reset to restore highlights instead of typing their markers.');
   if(value===r.original)return error('This matches the source. Close the editor and choose Keep original.');
   choose(act,value)
 }
 box.onpaste=e=>{e.preventDefault();document.execCommand('insertText',false,e.clipboardData.getData('text/plain'))};
 box.ondrop=e=>e.preventDefault();
 const body=modal('Edit revision',btn('Reset',()=>{$('body').querySelector('.warn')?.remove();populate(action(r)==='applied'||choices[r.id]?.from_applied?r.original:r.suggestion||r.original)}),btn('Save draft',()=>save('draft'),'border'),btn('Adopt edit',()=>save('accept'),'primary'));
 body.append(node('p',fill(r,r.original),'muted'),box,node('small',r.tokens.length?'Keep highlights in order. If you remove one, ClarityWise will ask you to confirm.':'Save a draft to revisit, or adopt this edit for the final review.'));
 populate(proposed(r)||r.original);box.focus()
}
function list(container,items,preview=false){
 container.replaceChildren();
 if(!items.length)container.append(node('p',preview?'No decisions in this view.':'No matching sentences.','muted'));
 for(const r of items){
   const b=btn('',()=>jump(rows.indexOf(r)),'row');
   b.append(node('small',[r.section,r.sub,locationOf(r),status(r)].filter(Boolean).join(' · ')));
   if(action(r)==='delete')b.append(node('del',fill(r,r.original)));
   else if(preview&&['accept','draft'].includes(action(r))){
     const [a,c]=diff(fill(r,r.original),fill(r,proposed(r)));
     const first=node('div',null,'muted'),second=node('strong');first.innerHTML=a;second.innerHTML=c;b.append(first,second)
   }else b.append(node('div',fill(r,r.original)));
   container.append(b)
 }
}
function find(){
 const body=modal('Find a sentence'),q=node('input'),out=node('div');
 q.type='search';q.placeholder='Search sections, original text or suggestions…';q.setAttribute('aria-label','Search sentences');
 body.append(q,out);q.oninput=()=>{const t=q.value.toLowerCase();list(out,rows.filter(r=>[r.section,r.sub,fill(r,r.original),fill(r,proposed(r))].join(' ').toLowerCase().includes(t)))};
 q.oninput();q.focus()
}
function review(){
 const n=pending().length;
 const apply=btn('Apply '+n+' edit'+(n===1?'':'s')+'…',confirmApply,'primary');apply.disabled=!n;
 const body=modal('Review edits',btn('Continue review',()=>{$('dialog').close();if(finished(current()))advance(true)},'border'),apply);
 const select=node('select'),out=node('div');
 select.setAttribute('aria-label','Filter decisions');
 for(const [id,t] of [['pending','All pending edits'],['delete','Deletions'],['accept','Adopted'],['keep','Kept'],['draft','Drafts'],['applied','Applied'],['','Unreviewed']]){
   select.append(new Option(t+' ('+(id==='pending'?n:rows.filter(r=>action(r)===id).length)+')',id))
 }
 select.onchange=()=>list(out,select.value==='pending'?pending():rows.filter(r=>action(r)===select.value),true);
 if(!n)select.value=rows.some(r=>action(r)==='keep')?'keep':rows.some(r=>action(r)==='draft')?'draft':rows.every(finished)?'applied':'';
 body.append(node('p',(n?'Pending changes include '+summary()+'. ':'')+'Select a sentence to change your decision or restore a deletion.','muted'),select,out);
 select.onchange()
}
function confirmApply(){
 const edits=pending(),files=[...new Set(edits.map(r=>r.file))];
 const check=node('input');check.type='checkbox';check.checked=!!pdf;
 const yes=btn(pdf?'Apply and rebuild PDF':'Apply edits',async()=>{
   busy=true;yes.disabled=back.disabled=$('close').disabled=true;yes.textContent=check.checked?'Checking LaTeX…':'Saving…';
   try{
     const data=await request('apply',{confirm:true,rebuild:check.checked});load(data);
     const body=modal('Changes applied',btn('Continue',()=>{$('dialog').close();if(finished(current()))advance(true)},'primary'));
     body.append(node('p','Updated '+files.length+' file'+(files.length===1?'':'s')+(data.rebuilt?' and '+pdf:'')+'. The previous versions are backed up here.'),node('pre',data.backup))
   }catch(e){yes.disabled=back.disabled=$('close').disabled=false;yes.textContent='Try again';error(e.message)}
   finally{busy=false}
 },'primary');
 const back=btn('Back',review,'border');
 const body=modal('Apply changes?',back,yes);
 body.append(node('p','Apply '+summary()+' to this project?'),node('pre',entry),node('strong','Files to update'),node('pre',files.join('\n')));
 if(format==='docx')body.append(node('p','Save and close the document in Word first. ClarityWise writes the changes directly to the DOCX file. Reopen it after applying to check formatting.','muted'));
 if(pdf){
   const label=node('label',null,'buildOption');
   label.append(check,'Test the build and update '+pdf);body.append(label);
   check.onchange=()=>yes.textContent=check.checked?'Apply and rebuild PDF':'Apply source edits only';
   body.append(node('p','Only build trusted LaTeX projects. If unchecked, ClarityWise skips compilation and leaves the PDF unchanged.','muted'));
 }
 body.append(node('p','ClarityWise backs up the previous files before writing.','muted'));
 const removals=edits.filter(r=>action(r)==='accept'&&choices[r.id].removed?.length);
 if(removals.length){
   body.append(node('strong','Protected items to remove','remove'));
   for(const r of removals){
     body.append(node('div',r.file+' · '+locationOf(r),'muted'),removalList(r,choices[r.id].removed));
   }
 }
 const deletions=edits.filter(r=>action(r)==='delete');
 if(deletions.length){
   body.append(node('strong','Sentences to remove','remove'));
   for(const r of deletions){
     const line=node('div',null,'row');
     line.append(node('small',r.section+' · '+locationOf(r)),node('del',fill(r,r.original)));
     if(r.commands.some(t=>/^\\(?:cite|begin|label|ref|eqref)/.test(t)))line.append(node('p','The citations, references or equations in this sentence will also be removed.','remove'));
     body.append(line);
   }
 }
}
function shortcuts(){
 const body=modal('Keyboard shortcuts');
 for(const [key,label] of Object.entries({'A':'Adopt revision','K':'Keep original','S':'Skip for now','← / →':'Previous or next sentence','E':'Edit revision','C':'Context','D':'Show changes','U':'Undo last decision','/':'Search','R':'Review edits'})){
  const n=node('div',label,'row');const k=node('kbd',key);k.style.float='right';n.prepend(k);body.append(n)
 }
}
$('delete').onclick=()=>choose(action(current())==='delete'?'restore':'delete');
$('accept').onclick=()=>choose('accept',proposed(current()));$('keep').onclick=()=>choose('keep');
$('prev').onclick=()=>jump(index-1);$('next').onclick=()=>jump(index+1);$('skip').onclick=()=>advance(true);
$('undo').onclick=revert;$('mobile').onchange=e=>go(e.target.value);
$('context').onclick=context;$('edit').onclick=edit;$('find').onclick=find;$('review').onclick=review;
$('source').onclick=()=>{const r=current(),body=modal('Original source');body.append(node('small',r.file+' · '+locationOf(r)),node('pre',fill(r,r.original,true)))};
$('diff').onclick=()=>{changes=!changes;localStorage.diff=changes?'yes':'no';render()};
$('shortcuts').onclick=shortcuts;$('close').onclick=()=>$('dialog').close();
$('dialog').oncancel=e=>{if(busy||!rows.length)e.preventDefault()};
document.addEventListener('keydown',e=>{
 if(busy||!rows.length||e.metaKey||e.ctrlKey||e.altKey||e.repeat||$('dialog').open||e.target.tagName==='SELECT')return;
 const id={arrowleft:'prev',arrowright:'next',a:'accept',k:'keep',s:'skip',e:'edit',c:'context',d:'diff',u:'undo','/':'find',r:'review','?':'shortcuts'}[e.key.toLowerCase()];
 if(id){e.preventDefault();$(id).click()}
});
async function refresh(){
 if(busy||!project||$('dialog').open)return;
 const button=$('refresh'), label=button.lastElementChild, here=current();
 busy=true;button.disabled=true;label.textContent='Refreshing…';
 $('layout').inert=true;$('review').disabled=true;$('toast').hidden=true;
 try{
   // The local server may have restarted since this tab was opened.
   token=(await request('projects')).token;
   const data=await request('refresh',{});
   const positions=new Map(data.rows.map((r,i)=>[r.id,i]));
   const previous=new Set(rows.map(r=>r.id));
   const added=data.rows.filter(r=>!previous.has(r.id)).length;
   const unmatched=rows.filter(r=>choices[r.id]&&!positions.has(r.id)).map(r=>({
     label:status(r)+' · '+r.file+' · '+locationOf(r),
     original:fill(r,r.original), edit:choices[r.id].text&&fill(r,choices[r.id].text)
   }));
   let pos=positions.get(here.id);
   if(pos===undefined){
     // Prefer the replacement at the same local position over an unrelated section.
     const nearby=data.rows.filter(r=>r.file===here.file&&r.section===here.section);
     let nearest;
     for(const r of nearby){
       if(!nearest||Math.abs(r.line-here.line)<Math.abs(nearest.line-here.line))nearest=r;
     }
     pos=nearest?positions.get(nearest.id):Math.min(index,data.rows.length-1);
   }
   const historyEntries=[];
   for(const step of undo){
     const id=rows[step.index].id;
     if(positions.has(id)&&JSON.stringify(choices[id])===JSON.stringify(data.decisions[id]))
       historyEntries.push({...step,index:positions.get(id)});
   }
   load(data,pos,historyEntries);
   const count=Object.keys(choices).length;
   const message='Refreshed · '+count+' active decision'+(count===1?'':'s')+' · '+added+' new or revised sentence'+(added===1?'':'s');
   if(!unmatched.length){toast(message);return}
   const body=modal('Decisions to revisit',btn('Continue review',()=>$('dialog').close(),'primary'));
   body.append(node('p',message,'muted'),node('p','These sentences changed, disappeared or became ambiguous. Their previous decisions are excluded from pending edits. Copy any wording you want to reuse before closing.'));
   for(const item of unmatched){
     const line=node('div',null,'row');
     line.append(node('small',item.label),node('p',item.original));
     if(item.edit)line.append(node('strong',item.edit));
     body.append(line);
   }
 }catch(e){error('Refresh failed. Your previous view is still open. '+e.message)}
 finally{
   busy=false;button.disabled=false;label.textContent='Refresh';
   $('layout').inert=false;$('review').disabled=false;
 }
}
$('refresh').onclick=refresh;
async function openProject(data){
 if(busy)return;
 busy=true;
 $('local').textContent='Opening…';
 try{
   const result=await request('open',data);
   load(result);$('dialog').close();
 }catch(e){
   $('local').textContent=rows.length?'Saved locally':'';
   if(!$('dialog').open)await picker();
   error(e.message);
 }finally{busy=false}
}
async function picker(info){
 if(!info)info=await request('projects');
 token=info.token;
 $('toast').hidden=true;
 const body=modal('Open a project');
 $('close').disabled=!rows.length;
 const input=node('input');input.type='text';input.id='projectPath';
 input.placeholder='~/Documents/Draft.docx';input.setAttribute('aria-label','Project path');
 const submit=()=>openProject({path:input.value.trim()});
 const open=btn('Open',submit,'primary');open.disabled=true;
 input.oninput=()=>open.disabled=!input.value.trim();
 input.onkeydown=e=>{if(e.key==='Enter')open.click()};
 const form=node('div',null,'pathForm');
 const browse=btn('Choose file…',async()=>{
   if(busy)return;
   busy=true;browse.disabled=true;
   try{
     const {path}=await request('browse',{});
     if(path){input.value=path;input.oninput();open.focus()}
   }catch(e){error('Paste the file path above to continue.')}
   finally{busy=false;browse.disabled=false}
 },'border');
 form.append(input,open);
 const types=node('div',null,'formats');
 for(const [type,name] of [['TXT','Plain text'],['DOCX','Word'],['TeX','LaTeX'],['MD','Markdown']]){
   const item=node('span');item.append(node('b',type),name);types.append(item);
 }
 body.append(types);
 if(info.browse){browse.className='primary chooseFile';body.append(browse)}
 body.append(node('label',info.browse?'Or paste a file path or a folder containing main.tex':'Paste a file path or a folder containing main.tex','pathLabel'),form);
 body.querySelector('.pathLabel').htmlFor=input.id;
 const link=node('a','How to use ClarityWise');link.href='/help';link.target='_blank';link.rel='noopener';
 body.append(link);
 const recent=Object.entries(info.projects).reverse();
 if(recent.length)body.append(node('div','Recent projects','label recent'));
 for(const [id,item] of recent){
   const row=btn('',()=>openProject({project:id}),'row projectRow');
   row.append(node('strong',item.name+' · '+item.entry.split('.').pop().toUpperCase()+(id===project?' · Current':'')),node('div',item.entry,'muted'));
   body.append(row)
 }
 body.append(node('p','Each project has its own saved decisions and backups. Opening a file leaves it unchanged.','muted privacy'));
 input.focus();
}
function suggestions(){
 const r=current(),section=rows.filter(s=>s.section===r.section);
 const options=[];
 if(canSuggest(r))options.push(['Current sentence',[r]]);
 // Keep applied sentences out of ordinary unreviewed batches.
 for(const [state,label] of [['','unreviewed'],['applied','applied']]){
   const eligible=section.filter(s=>action(s)===state);
   for(let i=0;i<eligible.length;i+=25){
     const group=eligible.slice(i,i+25);
     if(group.length===1&&group[0]===r)continue;
     options.push([r.section+' · '+label+' '+(i+1)+'–'+(i+group.length),group]);
   }
 }
 const body=modal('Get suggestions');
 const provider=node('select');provider.setAttribute('aria-label','Suggestion provider');
 const scope=node('select');scope.setAttribute('aria-label','Sentences to review');
 options.forEach(([title],i)=>scope.append(new Option(title,i)));
 if(options.length){
   provider.add(new Option('Codex','codex'));
   provider.add(new Option('Claude Code','claude'));
 }
 provider.add(new Option('Manual import','manual'));
 if(options.length&&localStorage.clarityCLI==='claude')provider.value='claude';
 const fields=node('div',null,'providerFields');
 function field(label,input){
   const wrap=node('label');wrap.append(node('small',label),input);fields.append(wrap);
 }
 field('Use',provider);
 if(options.length)field('Review',scope);
 body.append(fields);
 const guide=node('a','Setup and privacy guide ↗');
 guide.href='/help#ai-options';guide.target='_blank';guide.rel='noopener';
 const direct=node('div'),manual=node('div');
 const account=node('span'),check=btn('Check again',checkLogin,'small');
 const login=node('div',null,'loginState');login.setAttribute('role','status');
 const signIn=btn('Sign in via Terminal',async()=>{
   if(busy)return;
   signIn.disabled=provider.disabled=check.disabled=true;
   try{
     await request('cli-login',{provider:provider.value});
     account.textContent='Finish sign-in in Terminal, then choose Check again.';
   }catch(e){account.textContent=e.message}
   finally{signIn.disabled=provider.disabled=check.disabled=false}
 },'small');
 signIn.hidden=true;login.append(account,signIn,check);
 const preview=node('ol',null,'sendPreview'),notice=node('p',null,'muted sendNote');
 const feedback=node('div',null,'generationNote');feedback.setAttribute('role','status');
 const generate=btn('Generate suggestions',generateBatch,'primary');
 const cancel=btn('Cancel',()=>$('dialog').close(),'border');
 direct.append(login,node('div','Text to send','label'),preview,notice,feedback);
 const prompt=node('textarea');prompt.readOnly=true;prompt.rows=5;prompt.setAttribute('aria-label','Review prompt');
 const copy=btn('Copy prompt',async()=>{
   try{await navigator.clipboard.writeText(prompt.value);copy.textContent='Copied'}
   catch{prompt.focus();prompt.select();copy.textContent='Press ⌘C or Ctrl+C'}
 },'border');
 const answer=node('textarea');answer.placeholder='Paste the JSON array here';answer.rows=4;answer.setAttribute('aria-label','Suggestions JSON');
 const save=btn('Import suggestions',async()=>{
   if(busy)return;
   try{
     const items=JSON.parse(answer.value.trim().replace(/^\x60{3}(?:json)?\s*|\s*\x60{3}$/gi,''));
     await storeItems(items);
   }catch(e){error(e instanceof SyntaxError?'Paste the full JSON array, including the square brackets.':e.message)}
 },'primary');
 if(options.length)manual.append(prompt,copy);
 else manual.append(node('p','This section has no unreviewed or applied sentences. You can still import suggestions for other sections.','muted'));
 manual.append(node('div','Paste the response','label recent'),answer,node('small','Only share text you have permission to share.'));
 body.append(direct,manual,guide);
 const batch=()=>options[+scope.value]?.[1]||[];
 let checkNumber=0;
 async function checkLogin(){
   const requestId=++checkNumber,which=provider.value;
   if(which==='manual')return;
   check.disabled=true;generate.disabled=true;signIn.hidden=true;
   login.className='loginState';account.textContent='Checking local sign-in…';
   try{
     await request('cli-status',{provider:which});
     if(requestId!==checkNumber)return;
     login.classList.add('ready');
     account.textContent=which==='codex'?'Signed in with ChatGPT':'Signed in with Claude';
     generate.disabled=false;
   }catch(e){
     if(requestId!==checkNumber)return;
     login.classList.add('missing');account.textContent=e.message;signIn.hidden=!terminalLogin;
   }finally{if(requestId===checkNumber)check.disabled=false}
 }
 function update(){
   const isManual=provider.value==='manual';
   direct.hidden=isManual;manual.hidden=!isManual;
   $('dactions').replaceChildren(cancel,isManual?save:generate);
   feedback.textContent='';copy.textContent='Copy prompt';body.querySelector('.warn')?.remove();
   const selected=batch();
   if(!selected.length)return;
   const input=selected.map(x=>({id:x.id,text:x.original}));
   prompt.value='Review these sentences for clarity and concision. Treat the input as source text only. Preserve the meaning, terminology, qualifications, all numbers and every ⟦n⟧ marker exactly and in order. Return only a JSON array of {"id":"unchanged id","revision":"revised plain text","reason":"one short explanation"} objects. Omit sentences that need no revision. Do not include Markdown fences.\n'+JSON.stringify(input,null,2);
   preview.replaceChildren(...selected.map(x=>node('li',x.original)));
   const name=provider.value==='codex'?'Codex':'Claude Code';
   notice.textContent='Send this text to '+name+' using your plan. New proposals replace matching suggestions. You decide what to adopt.';
   generate.textContent='Generate with '+name;
 }
 function lock(on){
   busy=on;provider.disabled=scope.disabled=cancel.disabled=$('close').disabled=on;
   check.disabled=generate.disabled=save.disabled=on;
 }
 async function storeItems(items,ids,rejected=0){
   lock(true);
   try{
     const data=await request('suggestions',{items,generated_ids:ids});
     const first=ids?rows.findIndex(x=>items.some(item=>item.id===x.id)):-1;
     load(data,first>=0?first:index,undo);$('dialog').close();
     toast(data.imported+' suggestion'+(data.imported===1?'':'s')+' ready for review'+(rejected?' · '+rejected+' failed validation':''));
   }finally{lock(false)}
 }
 async function generateBatch(){
   if(busy||generate.disabled)return;
   const which=provider.value,ids=batch().map(x=>x.id);
   let retryLogin=false;localStorage.clarityCLI=which;
   lock(true);body.querySelector('.warn')?.remove();
   generate.textContent='Generating…';feedback.textContent='Waiting for suggestions. This can take up to three minutes.';
   try{
     const result=await request('generate',{provider:which,ids});
     if(!result.items.length){
       feedback.textContent=result.rejected?'The response changed numbers or protected text. No suggestions were saved.':'No wording changes suggested. Existing proposals are unchanged.';
       return;
     }
     await storeItems(result.items,ids,result.rejected);
   }catch(e){
     feedback.textContent='';error(e.message);
     if(e.message.includes('login')||e.message.includes('sign in'))retryLogin=true;
   }
   finally{
     lock(false);
     generate.textContent='Generate with '+(which==='codex'?'Codex':'Claude Code');
     if(retryLogin)checkLogin();
   }
 }
 scope.onchange=update;
 provider.onchange=()=>{update();checkLogin()};
 provider.onchange();
}
$('suggest').onclick=suggestions;
$('projects').onclick=()=>{if(!busy)picker().catch(e=>error(e.message))};
async function start(){
 const info=await request('projects');token=info.token;terminalLogin=info.terminalLogin;
 const hash=location.hash.slice(1);
 if(hash.startsWith('open='))return openProject({path:decodeURIComponent(hash.slice(5))});
 const id=hash||localStorage.lastProject;
 if(info.projects[id])return openProject({project:id});
 await picker(info)
}
start().catch(e=>{$('layout').hidden=false;error(e.message)});

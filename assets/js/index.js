let logTimer=null;
let creating=false;
let lastKey='';

// 初始化：确保登录前所有弹窗和遮罩都隐藏
(function init(){
  ['keyModal','resultModal'].forEach(id=>{
    const el=document.getElementById(id);
    if(el) el.classList.add('hidden');
  });
  const ov=document.getElementById('overlay');
  if(ov) ov.classList.remove('open');
})();

function toggleSidebar(){
  const s=document.getElementById('sidebar'),o=document.getElementById('overlay'),h=document.getElementById('hamburger');
  const open=!s.classList.contains('open');
  s.classList.toggle('open',open);
  o.classList.toggle('open',open);
  h.classList.toggle('hidden',open);
}
function closeSidebar(){
  const s=document.getElementById('sidebar'),o=document.getElementById('overlay'),h=document.getElementById('hamburger');
  if(s) s.classList.remove('open');
  if(o) o.classList.remove('open');
  if(h) h.classList.remove('hidden');
}
function showPage(p){
  document.querySelectorAll('.page').forEach(e=>e.classList.add('hidden'));
  document.getElementById('page-'+p).classList.remove('hidden');
  document.querySelectorAll('#sidebar .item').forEach(e=>e.classList.toggle('active',e.dataset.page===p));
  closeSidebar();
  if(p==='dashboard'){loadDashboard();startLogPolling();}
  else stopLogPolling();
  if(p==='apikey') loadKeys();
}
function doLogin(){
  const u=document.getElementById('loginUser').value;
  const p=document.getElementById('loginPass').value;
  const msg=document.getElementById('msg');
  msg.textContent='';
  fetch('/gui/login',{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({username:u,password:p})
  })
  .then(r=>r.json())
  .then(d=>{
    if(d.ok){
      document.getElementById('login').style.display='none';
      document.getElementById('app').style.display='block';
      // 登录成功先清掉所有弹窗状态
      closeKeyModal();
      closeResultModal();
      closeSidebar();
      if(d.need_change){
        showPage('user');
        document.getElementById('userMsg').textContent='首次登录，请先修改用户名和密码';
      }else{
        showPage('dashboard');
      }
    }else{
      msg.textContent=d.error||'登录失败';
    }
  })
  .catch(e=>{
    msg.textContent='请求失败：'+e.message;
  });
}
function loadDashboard(){
  fetch('/gui/dashboard').then(r=>r.json()).then(d=>{
    document.getElementById('dashModel').textContent=d.model||'-';
    document.getElementById('dashTokens').textContent=d.tokens||0;
  });
}
function loadLogs(){
  fetch('/gui/logs').then(r=>r.json()).then(d=>{
    const box=document.getElementById('logList');
    const logs=d.logs||[];
    box.textContent=logs.length?logs.join('\n'):'暂无日志';
    box.scrollTop=box.scrollHeight;
  });
}
function startLogPolling(){
  loadLogs();
  if(logTimer) clearInterval(logTimer);
  logTimer=setInterval(loadLogs,3000);
}
function stopLogPolling(){
  if(logTimer){clearInterval(logTimer);logTimer=null;}
}
function updateUser(){
  const name=document.getElementById('newName').value;
  const pass=document.getElementById('newPass').value;
  const cur=document.getElementById('curPass').value;
  fetch('/gui/user/update',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:name,password:pass,current:cur})})
    .then(r=>r.json()).then(d=>{
      document.getElementById('userMsg').textContent=d.ok?'已修改':'修改失败：'+(d.error||'');
    });
}
function openKeyModal(){
  creating=false;
  document.getElementById('keyModal').classList.remove('hidden');
  document.getElementById('keyName').value='';
  document.getElementById('keyMsg').textContent='';
}
function closeKeyModal(){
  document.getElementById('keyModal').classList.add('hidden');
  creating=false;
}
function createKey(){
  if(creating) return;
  const name=document.getElementById('keyName').value.trim();
  if(!name){document.getElementById('keyMsg').textContent='请填写名称';return;}
  creating=true;
  fetch('/gui/key/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:name})})
    .then(r=>r.json()).then(d=>{
      creating=false;
      if(d.ok){
        closeKeyModal();
        lastKey=d.key;
        document.getElementById('resultKey').textContent=d.key;
        document.getElementById('copyMsg').textContent='';
        document.getElementById('resultModal').classList.remove('hidden');
        loadKeys();
      }else{
        document.getElementById('keyMsg').textContent='创建失败：'+(d.error||'');
      }
    }).catch(()=>{
      creating=false;
      document.getElementById('keyMsg').textContent='网络错误，请重试';
    });
}
function closeResultModal(){
  document.getElementById('resultModal').classList.add('hidden');
  lastKey='';
}
function copyResultKey(){
  const msg=document.getElementById('copyMsg');
  if(!lastKey) return;
  if(navigator.clipboard && navigator.clipboard.writeText){
    navigator.clipboard.writeText(lastKey).then(()=>{
      msg.textContent='已复制到剪贴板';
    }).catch(()=>{
      fallbackCopy(lastKey,msg);
    });
  }else{
    fallbackCopy(lastKey,msg);
  }
}
function fallbackCopy(text,msg){
  const ta=document.createElement('textarea');
  ta.value=text;
  ta.style.position='fixed';
  ta.style.opacity='0';
  document.body.appendChild(ta);
  ta.select();
  try{
    document.execCommand('copy');
    msg.textContent='已复制到剪贴板';
  }catch(e){
    msg.textContent='复制失败，请长按手动复制';
  }
  document.body.removeChild(ta);
}
function deleteKey(id){
  if(!confirm('确定删除这个 API Key？')) return;
  fetch('/gui/key/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:id})})
    .then(r=>r.json()).then(()=>loadKeys());
}
function loadKeys(){
  fetch('/gui/keys').then(r=>r.json()).then(d=>{
    const box=document.getElementById('keyList');
    box.innerHTML='';
    (d.keys||[]).forEach(k=>{
      const tr=document.createElement('tr');
      const stars='*'.repeat(k.len||8);
      tr.innerHTML='<td>'+k.name+'</td><td>'+k.id+'</td><td>xfxz-'+stars+'</td><td><button class="btn-del" onclick="deleteKey(\''+k.id+'\')">删除</button></td>';
      box.appendChild(tr);
    });
  });
}
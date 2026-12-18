'use strict';
let state, criteria, token=document.querySelector('meta[name=csrf-token]').content, username=null, isAdmin=false, authMode='login', result=null;
const $=s=>document.querySelector(s);
const esc=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=v=>Number(v).toLocaleString('ru-RU',{maximumFractionDigits:6});
let noticeTimer, bodyTypes=[], transmissions=[], visibleCount=12, sortMode='default';
window.addEventListener('scroll',()=>document.body.classList.toggle('editing',window.scrollY>$('#goal-editor').offsetTop-window.innerHeight/2),{passive:true});
function notice(message,error=false){clearTimeout(noticeTimer);$('#notice').hidden=false;$('#notice').className=error?'error':'';$('#notice').textContent=message;if(!error)noticeTimer=setTimeout(()=>$('#notice').hidden=true,5500);}
function matchesFilters(car){const f=state.filters||{};return ['brand','body','transmission'].every(k=>!f[k]||car[k]===f[k])&&(!f.query||car.name.toLocaleLowerCase().includes(f.query.toLocaleLowerCase()));}
function renderOverview(){
  if(!state)return;
  const active=state.goals.filter(g=>!g.hard&&g.weight>0);
  $('#car-count').textContent=state.cars.filter(matchesFilters).length;
  $('#selected-count').textContent=state.cars.filter(c=>c.selected&&matchesFilters(c)).length;
  $('#active-count').textContent=active.length;
  const labels={price:'Цена',age:'Возраст',mileage:'Пробег',fuel:'Расход',power:'Мощность',trunk:'Багажник',clearance:'Клиренс',acceleration:'Разгон'};
  const levels=[...new Set(active.map(g=>g.priority))].sort((a,b)=>a-b);
  $('#priority-overview').innerHTML=levels.length?levels.map(p=>`<div class="priority-line"><b>P${p}</b><span>${active.filter(g=>g.priority===p).map(g=>labels[g.key]).join(' / ')}</span></div>`).join(''):'<div class="priority-line">Все мягкие цели отключены</div>';
}
function renderFilters(){
  for(const [key,items] of [['brand',[...new Set(state.cars.map(c=>c.brand))].sort()],['body',bodyTypes],['transmission',transmissions]]){
    const el=$('#filter-'+key),empty=el.options[0].textContent;
    const options=[...new Set([...items,...(state.filters[key]?[state.filters[key]]:[])])];
    el.innerHTML=`<option value="">${esc(empty)}</option>`+options.map(v=>`<option value="${esc(v)}">${esc(v)}</option>`).join('');el.value=state.filters[key]||'';
  }
  $('#search').value=state.filters.query||'';
}
function renderCards(){
  const list=state.cars.map((c,i)=>({c,i})).filter(({c})=>matchesFilters(c));
  if(sortMode==='price-asc')list.sort((a,b)=>a.c.values.price-b.c.values.price||a.c.name.localeCompare(b.c.name,'ru'));
  if(sortMode==='price-desc')list.sort((a,b)=>b.c.values.price-a.c.values.price||a.c.name.localeCompare(b.c.name,'ru'));
  if(sortMode==='alphabet')list.sort((a,b)=>a.c.name.localeCompare(b.c.name,'ru'));
  $('#car-cards').innerHTML=list.slice(0,visibleCount).map(({c,i})=>`<article class="car-card ${c.selected?'':'not-selected'}"><div class="car-photo ${c.image_key?'':'empty'}">${c.image_key?`<img src="/static/cars/${esc(c.image_key)}.jpg" alt="${esc(c.brand)} — иллюстрация модели" loading="lazy">`:'Фото модели пока нет'}</div><div class="car-content"><h3 class="car-title">${esc(c.name)}</h3><div class="car-price">${fmt(c.values.price)} ₽</div><p class="car-subtitle">${state.reference_year-c.values.age} г. · ${fmt(c.values.mileage)} км · ${esc(c.transmission)}</p><div class="car-specs"><span>Кузов<b>${esc(c.body)}</b></span><span>Мощность<b>${fmt(c.values.power)} л. с.</b></span><span>Расход<b>${fmt(c.values.fuel)} л/100 км</b></span><span>Багажник<b>${fmt(c.values.trunk)} л</b></span></div></div><div class="car-bottom"><label class="compare-label"><input type="checkbox" data-select="${i}" ${c.selected?'checked':''}>В сравнении</label><a href="#" data-detail="${i}">Характеристики →</a></div></article>`).join('')||'<div class="panel"><h2>Ничего не найдено</h2><p class="muted">Попробуйте другую марку или сбросьте фильтры.</p></div>';
  $("#show-more").hidden=list.length<=visibleCount;
  $("#show-more").textContent=`Показать ещё автомобили (${Math.min(12,list.length-visibleCount)} из ${list.length-visibleCount})`;
  renderOverview();
}

async function api(url,method='GET',body){const r=await fetch(url,{method,headers:{'Content-Type':'application/json','X-CSRF-Token':token},...(body!==undefined?{body:JSON.stringify(body)}:{})});const data=await r.json();if(!r.ok){if(r.status===401)$('#auth').showModal();throw Error(data.error||'Ошибка запроса');}return data;}
function account(){$('#admin-nav').hidden=!isAdmin;$('#car-editor').hidden=!isAdmin;const el=$('#account');el.replaceChildren();let b=document.createElement('button');b.textContent=username?'Выйти':'Войти / Регистрация';if(username){let n=document.createElement('span');n.textContent=username;el.append(n);}b.onclick=async()=>{if(username){try{const d=await api('/api/auth/logout','POST',{});token=d.csrf;username=null;isAdmin=false;result=null;$('#results').hidden=true;$('#run-list').replaceChildren();const fresh=await api('/api/bootstrap');state=fresh.demo;account();render();showTab('workspace');notice('Вы вышли из аккаунта');}catch(e){notice(e.message,true);}}else{authMode='login';updateAuthMode();$('#auth').showModal();}};el.append(b);}
function render(){result=null;visibleCount=12;$('#results').hidden=true;$('#title').value=state.title;$('#reference-year').value=state.reference_year;renderFilters();$('#goals tbody').innerHTML=state.goals.map((g,i)=>{const c=criteria[i];return `<tr><td><b>${esc(c.label)}</b><small>${esc(c.unit)}</small></td><td><select aria-label="Условие ${esc(c.label)}" data-i="${i}" data-field="direction">${[['le','Не больше ≤'],['ge','Не меньше ≥'],['eq','Равно =']].map(([v,t])=>`<option value="${v}" ${v===g.direction?'selected':''}>${t}</option>`).join('')}</select></td>${[['target',g.target,c.min,c.max],['priority',g.priority,1,5],['weight',g.weight,0,1000],['scale',g.scale,.000001,1e9]].map(([f,v,min,max])=>`<td><input aria-label="${f} ${esc(c.label)}" type="number" step="${f==='priority'?'1':'any'}" min="${min}" max="${max}" data-i="${i}" data-field="${f}" value="${v}" required></td>`).join('')}<td><input aria-label="Жёсткое условие ${esc(c.label)}" type="checkbox" data-i="${i}" data-field="hard" ${g.hard?'checked':''}></td></tr>`;}).join('');renderCars();renderOverview();$('#dirty').textContent='Текущие параметры · выполните расчёт';}
function renderCars(){
  $('#cars thead').innerHTML=`<tr><th>Автомобиль</th><th>Марка</th><th>Кузов</th><th>Коробка</th>${criteria.map(c=>`<th>${esc(c.label)}<br>${esc(c.unit)}</th>`).join('')}<th></th></tr>`;
  $('#cars tbody').innerHTML=state.cars.map((c,i)=>`<tr id="car-row-${i}"><td><input aria-label="Название автомобиля ${i+1}" type="text" data-i="${i}" data-key="name" value="${esc(c.name)}" maxlength="120" required></td><td><input aria-label="Марка автомобиля ${i+1}" type="text" data-i="${i}" data-key="brand" value="${esc(c.brand)}" maxlength="40" required></td>${[['body',bodyTypes],['transmission',transmissions]].map(([key,items])=>`<td><select aria-label="${key} ${esc(c.name)}" data-i="${i}" data-key="${key}">${items.map(v=>`<option ${v===c[key]?'selected':''}>${esc(v)}</option>`).join('')}</select></td>`).join('')}${criteria.map(k=>`<td><input aria-label="${esc(c.name)} ${esc(k.label)}" type="number" step="${k.key==='age'?'1':'any'}" min="${k.min}" max="${k.max}" data-i="${i}" data-key="${k.key}" value="${c.values[k.key]}" required></td>`).join('')}<td><button data-remove="${i}" aria-label="Удалить ${esc(c.name)}">×</button></td></tr>`).join('');renderCards();
}

function dirty(){renderOverview();result=null;$('#results').hidden=true;$('#dirty').textContent='Параметры изменены · нужен новый расчёт';}
function collect(){const inputs=[...$('#workspace').querySelectorAll('input,select')];const invalid=inputs.find(el=>!el.checkValidity());if(invalid){if(invalid.closest('#car-editor'))$('#car-editor').open=true;invalid.reportValidity();throw Error('Проверьте заполнение полей');}state.title=$('#title').value;return structuredClone(state);}
$('#goals').addEventListener('input',e=>{const el=e.target;if(el.dataset.field){state.goals[+el.dataset.i][el.dataset.field]=el.type==='checkbox'?el.checked:el.tagName==='SELECT'?el.value:+el.value;dirty();}});
$('#cars').addEventListener('input',e=>{const el=e.target;if(el.dataset.key){const s=state.cars[+el.dataset.i];if(['name','brand','body','transmission'].includes(el.dataset.key))s[el.dataset.key]=el.value;else s.values[el.dataset.key]=+el.value;renderCards();dirty();}});
$('#cars').addEventListener('click',e=>{const b=e.target.closest('[data-remove]');if(!b)return;if(state.cars.length===1)return notice('Нужен хотя бы один автомобиль',true);state.cars.splice(+b.dataset.remove,1);renderCars();dirty();});
$('#title').oninput=()=>{state.title=$('#title').value;dirty();};
$('#add').onclick=()=>{if(state.cars.length>=200)return notice('Лимит: 200 автомобилей',true);let n=1;while(state.cars.some(s=>s.name===`Новый автомобиль ${n}`))n++;state.cars.push({name:`Новый автомобиль ${n}`,brand:'Другая',body:'Седан',transmission:'Автомат',image_key:'',selected:true,values:Object.fromEntries(criteria.map(c=>[c.key,0]))});renderFilters();renderCars();dirty();};
$('#zero').onclick=()=>{state.goals.forEach(g=>g.weight=0);render();dirty();};
$('#ones').onclick=()=>{state.goals.forEach(g=>g.weight=1);render();dirty();};
async function busy(button,fn){button.disabled=true;try{await fn();}catch(e){notice(e.message,true);}finally{button.disabled=false;}}
$('#calculate').onclick=()=>busy($('#calculate'),async()=>{result=await api('/api/calculate','POST',{scenario:collect()});renderResult(result);$('#dirty').textContent=`Расчёт №${result.run_id} · сохранён в истории`;$('#results').scrollIntoView({behavior:'smooth',block:'start'});});
function renderResult(r){const root=$('#results');root.hidden=false;root.innerHTML=`<div class="winner"><div class="eyebrow">03 / РЕЗУЛЬТАТ РЕШЕНИЯ</div><h2>${r.status==='infeasible'?'Нет допустимого решения':r.winners.length>1?`Равноценные решения: ${r.winners.length}`:esc(r.winners[0])}</h2>${r.winners.length>1?`<p>${r.winners.map(esc).join(' · ')}</p>`:''}</div><h2>Последовательность принятия решения</h2><div class="stages">${r.stages.map(s=>`<article class="stage"><strong>P${s.priority}</strong><progress value="${s.after}" max="${s.before}" aria-label="После P${s.priority}: ${s.after} из ${s.before}"></progress><p>Осталось ${s.after} из ${s.before}<br>Минимум: ${fmt(s.optimum)}</p><small>${s.survivors.map(esc).join(', ')}</small></article>`).join('')||'<p class="muted">Этапы отсутствуют: нет активных мягких целей или допустимых объектов.</p>'}</div>${r.ranking.length?`<div class="panel"><div class="ranking-heading"><h2>Рейтинг допустимых автомобилей</h2><button class="ai-open" type="button" id="ai-open">✦ Узнайте подробнее с AI <span>↗</span></button></div><p class="hint">Вектор сравнивается слева направо. Одинаковые векторы имеют одинаковое место.</p><div class="table-scroll"><table><thead><tr><th>Место</th><th>Автомобиль</th>${r.levels.map(p=>`<th>P${p}</th>`).join('')}</tr></thead><tbody>${r.ranking.map(x=>`<tr class="rank-clickable ${x.rank===1?'rank-first':''}" data-rank-car="${esc(x.name)}" tabindex="0" aria-label="Открыть карточку ${esc(x.name)}"><td>${x.rank}</td><td>${esc(x.name)}</td>${x.vector.map(v=>`<td>${fmt(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div></div>`:''}${r.ranking.map(x=>`<details class="panel"><summary>Отклонения: ${esc(x.name)}</summary><div class="table-scroll"><table><thead><tr><th>Критерий</th><th>Факт</th><th>Цель</th><th>d⁻</th><th>d⁺</th><th>Взвешенный штраф</th></tr></thead><tbody>${x.details.map((d,i)=>`<tr><td>${esc(criteria[i].label)}${d.hard?' (жёсткое)':d.weight===0?' (отключён)':''}</td><td>${fmt(d.value)}</td><td>${fmt(d.target)}</td><td>${fmt(d.minus)}</td><td>${fmt(d.plus)}</td><td>${fmt(d.contribution)}</td></tr>`).join('')}</tbody></table></div></details>`).join('')}${r.excluded.length?`<div class="panel"><h2>Исключены по жёстким ограничениям</h2>${r.excluded.map(x=>`<p>${esc(x.name)}: ${x.reasons.map(k=>esc((criteria.find(c=>c.key===k)?.label||k))).join(', ')}</p>`).join('')}</div>`:''}`;}
async function showTab(id){document.querySelectorAll('.tab').forEach(t=>t.hidden=t.id!==id);document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('selected',b.dataset.tab===id));$('#breadcrumb').textContent=document.querySelector(`[data-tab=${id}]`).textContent;try{if(id==='admin'){const users=await api('/api/admin/users');$('#admin-users').innerHTML=`<div class="table-scroll"><table><thead><tr><th>№</th><th>Логин</th><th>Роль</th></tr></thead><tbody>${users.map(u=>`<tr><td>${u.id}</td><td>${esc(u.username)}</td><td>${u.is_admin?'Администратор':'Пользователь'}</td></tr>`).join('')}</tbody></table></div>`;}if(id==='history'){const list=await api('/api/runs');$('#run-list').innerHTML=list.map(r=>`<div class="list-row"><div><b>${esc(r.title)}</b><small>№${r.id} · ${esc(r.created)} UTC · ${esc(r.status)}</small></div><button data-run="${r.id}">Открыть результат</button></div>`).join('')||'<div class="panel">Выполните первый расчёт в рабочей области.</div>';}}catch(e){notice(e.message,true);}}
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>showTab(b.dataset.tab));
$('#run-list').onclick=async e=>{if(!e.target.dataset.run)return;try{const d=await api(`/api/runs/${e.target.dataset.run}`);state=d.scenario;render();showTab('workspace');result=d.result;renderResult(result);$('#dirty').textContent=`Снимок расчёта №${result.run_id}`;}catch(err){notice(err.message,true);}};
function updateAuthMode(){$('#auth-title').textContent=authMode==='login'?'Вход в DreamCar':'Создание аккаунта';$('#auth-submit').textContent=authMode==='login'?'Войти':'Зарегистрироваться';$('#auth-switch').textContent=authMode==='login'?'Создать аккаунт':'Уже есть аккаунт';$('#auth-error').textContent='';$('#auth-form [name=password]').autocomplete=authMode==='login'?'current-password':'new-password';$('#auth-form [name=password]').minLength=authMode==='login'?1:8;}
$('#auth-switch').onclick=()=>{authMode=authMode==='login'?'register':'login';updateAuthMode();};
$('#auth-close').onclick=()=>$('#auth').close();
$('#auth-form').onsubmit=async e=>{e.preventDefault();$('#auth-submit').disabled=true;try{const f=new FormData(e.target);const d=await api(`/api/auth/${authMode}`,'POST',Object.fromEntries(f));token=d.csrf;username=d.username;isAdmin=d.is_admin;const fresh=await api('/api/bootstrap');state=fresh.demo;account();render();$('#auth').close();$('#auth-error').textContent='';e.target.reset();notice('Вы вошли. Теперь можно выполнять расчёты и просматривать историю.');}catch(err){$('#auth-error').textContent=err.message;}finally{$('#auth-submit').disabled=false;}};
(async()=>{try{const d=await api('/api/bootstrap');bodyTypes=d.body_types;transmissions=d.transmissions;token=d.csrf;username=d.username;isAdmin=d.is_admin;criteria=d.criteria;state=d.demo;account();render();}catch(e){notice(e.message,true);}})();

$('#reference-year').oninput=()=>{state.reference_year=+$('#reference-year').value;renderCards();dirty();};
for(const key of ['brand','body','transmission'])$('#filter-'+key).onchange=e=>{state.filters[key]=e.target.value;visibleCount=12;renderCards();dirty();};
$('#search').oninput=e=>{state.filters.query=e.target.value;visibleCount=12;renderCards();dirty();};
$('#reset-filters').onclick=()=>{state.filters={brand:'',body:'',transmission:'',query:''};visibleCount=12;renderFilters();renderCards();dirty();};
$('#sort-cars').onchange=e=>{sortMode=e.target.value;visibleCount=12;renderCards();};
$('#show-more').onclick=()=>{visibleCount+=12;renderCards();};
$('#car-cards').addEventListener('change',e=>{if(e.target.dataset.select!==undefined){state.cars[+e.target.dataset.select].selected=e.target.checked;renderCards();dirty();}});
$('#car-cards').addEventListener('click',e=>{const a=e.target.closest('[data-detail]');if(a){e.preventDefault();openCarDetail(state.cars[+a.dataset.detail].name);}});
$('#open-catalog-editor').onclick=()=>{showTab('workspace');$('#car-editor').open=true;$('#car-editor').scrollIntoView({behavior:'smooth'});};
$('#save-catalog').onclick=()=>busy($('#save-catalog'),async()=>{const d=await api('/api/admin/catalog','PUT',{cars:collect().cars});state.cars=d.cars;renderFilters();renderCars();dirty();notice('Каталог сохранён и доступен всем пользователям');});

function openCarDetail(name){
  const car=state.cars.find(c=>c.name===name);
  if(!car)return notice('Автомобиль не найден в этом подборе',true);
  const photo=car.image_key?`<img src="/static/cars/${esc(car.image_key)}.jpg" alt="${esc(car.name)} — иллюстрация модели">`:'<div class="car-detail-placeholder">Фото модели пока нет</div>';
  $('#car-detail-content').innerHTML=`<div class="car-detail-photo">${photo}</div><div class="car-detail-body"><div class="eyebrow">КАРТОЧКА АВТОМОБИЛЯ</div><h2 id="car-detail-title">${esc(car.name)}</h2><div class="car-detail-price">${fmt(car.values.price)} ₽</div><p class="muted">${state.reference_year-car.values.age} г. · ${fmt(car.values.mileage)} км · ${esc(car.body)} · ${esc(car.transmission)}</p><div class="car-detail-specs">${criteria.map(c=>`<div><span>${esc(c.label)}</span><b>${fmt(car.values[c.key])} ${esc(c.unit)}</b></div>`).join('')}</div><p class="hint">Фотография иллюстрирует модель. Характеристики заданы для расчёта.</p></div>`;
  $('#car-detail').showModal();
}
$('#results').addEventListener('click',e=>{const row=e.target.closest('[data-rank-car]');if(row)openCarDetail(row.dataset.rankCar);});
$('#results').addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.matches('[data-rank-car]')){e.preventDefault();openCarDetail(e.target.dataset.rankCar);}});
$('#car-detail-close').onclick=()=>$('#car-detail').close();


// Контекст рейтинга хранится на сервере; в запрос передаётся только номер расчёта.
let aiRunId=null, aiHistory=[], aiBusy=false;
$('#results').addEventListener('click',e=>{
  if(!e.target.closest('#ai-open'))return;
  if(aiBusy){$('#ai-chat').showModal();return;}
  aiRunId=result.run_id;aiHistory=[];$('#ai-messages').replaceChildren();
  $('#ai-chat').showModal();
  askAI('Представь каждый из первых десяти автомобилей как консультант автосалона: одна короткая фраза на автомобиль. Назови модель, тип кузова и одну или две конкретные особенности из данных, объясни, кому она может подойти. Заверши кратким выводом о лидерах и не выделяй единственного победителя среди равноценных.', true);
});
$('#ai-close').onclick=()=>$('#ai-chat').close();
function aiMessage(role,text=''){
  const box=document.createElement('div');box.className=`ai-message ${role}`;
  const label=document.createElement('small');label.textContent=role==='user'?'ВЫ':'DREAMCAR AI';
  const content=document.createElement('div');content.className='ai-content';
  if(role==='user')content.textContent=text;else content.innerHTML=DOMPurify.sanitize(marked.parse(text));
  box.append(label,content);$('#ai-messages').append(box);$('#ai-messages').scrollTop=$('#ai-messages').scrollHeight;return content;
}
$('#ai-form').onsubmit=e=>{e.preventDefault();const input=$('#ai-input'),question=input.value.trim();if(!question||aiBusy)return;input.value='';askAI(question);};
async function askAI(question, automatic=false){
  if(aiBusy||!result)return;
  const input=$('#ai-input');
  aiBusy=true;$('#ai-send').disabled=true;if(!automatic)aiMessage('user',question);
  const content=aiMessage('assistant','Думаю…');let answer='';
  const conversation=[...aiHistory,{role:'user',content:question}].slice(-11);
  try{
    const response=await fetch('/api/ai/chat',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':token},body:JSON.stringify({run_id:aiRunId,messages:conversation})});
    if(!response.ok){const error=await response.json();throw Error(error.error||'Не удалось получить ответ');}
    const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='',done=false;
    while(!done){const part=await reader.read();done=part.done;buffer+=decoder.decode(part.value||new Uint8Array(),{stream:!done});let split;
      while((split=buffer.indexOf('\n\n'))!==-1){const frame=buffer.slice(0,split);buffer=buffer.slice(split+2);for(const line of frame.split('\n')){if(!line.startsWith('data: '))continue;const data=JSON.parse(line.slice(6));if(data.error)throw Error(data.error);if(data.text){answer+=data.text;content.innerHTML=DOMPurify.sanitize(marked.parse(answer));$('#ai-messages').scrollTop=$('#ai-messages').scrollHeight;}}}
    }
    if(!answer)throw Error('Модель не вернула ответ. Попробуйте ещё раз.');
    aiHistory=[...conversation,{role:'assistant',content:answer}].slice(-10);
  }catch(err){content.textContent=err.message;content.classList.add('ai-error');}
  finally{aiBusy=false;$('#ai-send').disabled=false;if($('#ai-chat').open)input.focus();}
}

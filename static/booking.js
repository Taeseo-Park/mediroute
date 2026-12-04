'use strict';
const book = {member:null,csrf:'',tab:'upcoming',professor:null,field:null,standard:null,selectedSlot:null,selectedDate:null,month:null,slots:[],waits:[],calendarTab:'slots',scheduleReturn:'results',detail:null,completed:null,sort:'expertise',scheduleToken:0,routeReturn:'results'};
const $b = id => document.getElementById(id);
function bmsg(id,msg=''){ $b(id).textContent=msg; }
function bbutton(label,fn,cls='btn btn-outline'){ const e=text('button',label,cls);e.type='button';e.addEventListener('click',fn);return e; }
async function bfetch(path,body){
  const opt=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':book.csrf},body:JSON.stringify(body)};
  const res=await fetch(path,{...opt,cache:'no-store'});const d=await res.json();
  if(d.csrf)book.csrf=d.csrf;
  if(!res.ok){if(res.status===401&&book.member){book.member=null;showScreen('login');}const e=new Error(d.error||`HTTP ${res.status}`);e.status=res.status;throw e;}return d;
}
function formData(e){return Object.fromEntries(new FormData(e));}
function setMember(m){book.member=m;state.origin=null;state.professors=[];state.chosenProfessor=null;book.completed=null;book.detail=null;}
function displayInfo(root,rows){const dl=document.createElement('dl');for(const [k,v] of rows){dl.append(text('dt',k),text('dd',String(v??'—')));}root.replaceChildren(dl);}
function slotLabel(s){return s?`${s.date} ${s.time}`:'예약 가능 일정 없음';}
function prefs(){return {days:[...document.querySelectorAll('input[name="prefDay"]:checked')].map(x=>x.value).join(','),period:$b('prefPeriod').value};}
function currentField(){const d=state.fieldIds[state.department],u=d?.upper[state.category];return {standard:d?.standard_code,field:state.detail.startsWith('잘 모르겠어요')?u?.id:u?.details[state.detail]};}
function kstDate(){return new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());}
async function goBooking(screen){
  if(!book.member&&!['login','signup'].includes(screen)){showScreen('login');return;}
  showScreen(screen);
  if(screen==='home')await loadHome();
  if(screen==='mypage')await loadMy();
  if(screen==='directory')await loadDirectory();
}
function showBookingNav(screen){
  const nav=$b('bookingNav');nav.hidden=!book.member||['login','signup'].includes(screen);
  nav.querySelectorAll('button').forEach(x=>x.classList.toggle('active',x.dataset.screen===screen||x.dataset.screen==='intake'&&['results','schedule','confirm','done','route','waitconfirm','waitdone'].includes(screen)||x.dataset.screen==='mypage'&&['resdetail','waitoffer'].includes(screen)));
}
async function loadHome(){
  bmsg('homeName',`${book.member.name} 님`);bmsg('homeId',`통합 회원ID: ${book.member.id} (로그인에 사용)`);bmsg('homeMessage');
  try{const d=await bfetch('/api/reservations');if(state.screen!=='home')return;const u=$b('homeUpcoming'),w=$b('homeWaiting');u.replaceChildren();w.replaceChildren();if(d.upcoming.length)u.append(resCard(d.upcoming[0],'upcoming'));else u.append(text('p','다가오는 예약이 없습니다.','booking-note'));if(d.waiting.length)w.append(waitCard(d.waiting[0]));else w.append(text('p','대기 중인 예약이 없습니다.','booking-note'));}catch(e){bmsg('homeMessage',e.message);}
}
function resCard(r,tab){const c=document.createElement('article');c.className='booking-card';c.append(text('small',r.status,'booking-kicker'),text('h3',`${r.date} ${r.time}`),text('p',`${r.hospital_name} · ${r.professor_name} 교수`));const a=document.createElement('div');a.className='booking-actions';a.append(bbutton('상세 보기',()=>openDetail(r.id)));if(tab==='upcoming')a.append(bbutton('예약 취소',()=>openCancel(r),'btn booking-danger'));if(tab==='past'&&r.field_id)a.append(bbutton('같은 교수 다시 예약',()=>openSchedule({id:r.professor_id,name:r.professor_name,hospital_id:r.hospital_id,department:r.department},'slots',null,{field:r.field_id,standard:r.standard_code,label:r.field_name,returnTo:'mypage'})));c.append(a);return c;}
function waitCard(w){return waitCardLive(w);}

async function loadMy(){bmsg('myName',`${book.member.name} · ${book.member.id}`);bmsg('myMessage');$b('myTabs').querySelectorAll('button').forEach(x=>x.classList.toggle('active',x.dataset.tab===book.tab));try{const d=await bfetch('/api/reservations');if(state.screen!=='mypage')return;const rows=d[book.tab]||[],root=$b('myList');root.replaceChildren();for(const r of rows)root.append(book.tab==='waiting'?waitCard(r):resCard(r,book.tab));if(!rows.length)root.append(text('p','해당 내역이 없습니다.','booking-note'));}catch(e){bmsg('myMessage',e.message);}}
async function loadDirectory(){bmsg('directoryMessage');try{const d=await bfetch('/api/hospital-directory'),root=$b('directoryList');root.replaceChildren();for(const h of d.hospitals){const c=document.createElement('article');c.className='booking-card';c.append(text('strong',h.name),text('p',h.address||''));if(h.phone){const a=text('a',`☎ ${h.phone}`,'btn btn-outline');a.href='tel:'+String(h.phone).replace(/[^0-9+]/g,'');c.append(a);}root.append(c);}}catch(e){bmsg('directoryMessage',e.message);}}
function renderBookingRecommendations(){
  const root=$b('recommendations');root.replaceChildren();
  bmsg('resultsTitle',`${state.category} 분야 추천 교수`);bmsg('resultsDescription',`${state.department} · ${state.detail} · ${book.sort==='fast'?'빠른 예약순':'진료 전문성순'}`);
  const sorted=[...state.professors];if(book.sort==='fast')sorted.sort((a,b)=>{const x=a.first_available?slotLabel(a.first_available):'9999',y=b.first_available?slotLabel(b.first_available):'9999';return x.localeCompare(y)||b.expertise_score-a.expertise_score||a.rank-b.rank;});
  bmsg('recommendationCount',`추천 교수 ${sorted.length}명 · ${Math.min(state.shown,sorted.length)}명 표시`);
  if(!sorted.length)root.append(text('p','조건에 맞는 추천 교수가 없습니다.','empty-route'));
  for(const [index,p] of sorted.slice(0,state.shown).entries()){
    const c=document.createElement('article');c.className='professor-card booking-result-card';const head=document.createElement('div');head.className='booking-result-head';const info=document.createElement('div');info.append(text('small',hospitalFor(p)?.name||p.hospital_id,'booking-kicker'),text('h3',`${index+1}. ${p.name} 교수`),text('p',p.department,'professor-affiliation'));
    if(p.profile_url){try{const u=new URL(p.profile_url);if(['http:','https:'].includes(u.protocol)){const a=text('a','교수 프로필 보기 ↗','booking-profile');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';info.append(a);}}catch{}}
    head.append(info,bbutton('길찾기',()=>{book.routeReturn='results';openRouteFor(p);},'btn btn-outline navigate-btn'));c.append(head,text('p',p.specialty||'','professor-specialty'),text('strong',`해당 분야 진료 전문성 ${Number(p.expertise_score_100).toFixed(1)}점`));const bar=document.createElement('div');bar.className='booking-score-bar';const fill=document.createElement('span');fill.style.width=`${Math.max(0,Math.min(100,Number(p.expertise_score_100)||0))}%`;bar.append(fill);c.append(bar);if(p.booking_notice)c.append(text('p',p.booking_notice,'booking-alert'));
    const pair=document.createElement('div');pair.className='booking-slot-pair';for(const [label,s] of [['가장 빠른 예약',p.first_available],['두 번째 예약',p.second_available]]){const btn=bbutton(`${label}\n${slotLabel(s)}`,()=>openSchedule(p,'slots',s),'btn btn-outline');btn.style.whiteSpace='pre-line';btn.disabled=!s;pair.append(btn);}c.append(pair);
    const actions=document.createElement('div');actions.className='booking-actions';if(p.first_available){actions.append(bbutton('가장 빠른 예약',()=>openSchedule(p,'slots',p.first_available),'btn btn-primary'),bbutton('다른 일정 보기',()=>openSchedule(p)));}else{actions.append(bbutton('전체 일정 보기',()=>openSchedule(p,'slots',null,{all:true})),bbutton('대기 날짜 고르기',()=>openSchedule(p,'wait')));}c.append(actions);root.append(c);
  }$b('showMoreRecommendations').hidden=state.shown>=sorted.length;
}
async function openSchedule(p,tab='slots',slot=null,opts={}){
  const f=currentField();book.professor=p;book.field=opts.field||f.field;book.standard=opts.standard||f.standard;book.fieldLabel=opts.label||state.detail;book.calendarTab=tab;book.scheduleReturn=opts.returnTo||'results';book.selectedSlot=null;book.selectedDate=null;book.slots=[];book.waits=[];$b('allSlots').checked=!!opts.all||opts.returnTo==='mypage';bmsg('scheduleTitle',`${p.name} 교수`);bmsg('scheduleSubtitle',`${hospitalFor(p)?.name||p.hospital_id} · ${p.department||''}`);showScreen('schedule');await reloadSchedule(slot,true);
}
async function reloadSchedule(initialSlot=null,resetMonth=false,preferredDate=null){
  const token=++book.scheduleToken;const p=book.professor;if(!p)return;const tab=book.calendarTab;$b('waitGuideArea').hidden=tab==='wait';book.selectedSlot=null;book.selectedDate=null;bmsg('scheduleMessage','일정을 불러오는 중...');$b('scheduleNext').disabled=true;$b('scheduleNext').classList.toggle('wait-primary',tab==='wait');$b('selectedDayInfo').replaceChildren();$b('calendarDays').replaceChildren();$b('slotTab').classList.toggle('active',tab==='slots');$b('waitTab').classList.toggle('active',tab==='wait');$b('allSlotsLabel').hidden=tab!=='slots';
  try{const q=new URLSearchParams($b('allSlots').checked?{period:'any'}:prefs());const data=await bfetch(`/api/professors/${encodeURIComponent(p.id)}/${tab==='slots'?'slots?'+q.toString():'wait-dates'}`);if(token!==book.scheduleToken||state.screen!=='schedule')return;if(tab==='slots'){book.slots=data.slots;book.waits=[];bmsg('weeklyPattern',(data.weekly||[]).map(w=>w.day+' '+w.period).join(' · '));}else{book.waits=data.dates;book.slots=[];bmsg('weeklyPattern','날짜와 원하는 시간을 선택하세요. 예약 또는 우선 배정 중인 시간에만 대기할 수 있습니다.');}
    const dates=(tab==='slots'?book.slots:book.waits).map(x=>x.date);if(resetMonth||!book.month)book.month=(initialSlot?.date||(preferredDate&&dates.includes(preferredDate)?preferredDate:null)||dates[0]||kstDate()).slice(0,7);if(initialSlot&&book.slots.some(x=>x.id===initialSlot.id)){book.selectedDate=initialSlot.date;book.selectedSlot=book.slots.find(x=>x.id===initialSlot.id);}else if(tab==='wait'){book.selectedDate=book.waits.find(x=>x.date===(initialSlot?.date||preferredDate)&&x.open_count>0)?.date||book.waits.find(x=>x.open_count>0&&x.date.startsWith(book.month))?.date||null;if(initialSlot&&book.selectedDate===initialSlot.date)book.selectedSlot=book.waits.find(x=>x.date===book.selectedDate)?.slots.find(s=>s.id===initialSlot.id&&s.eligible)||null;}else if(dates[0])book.selectedDate=dates[0];bmsg('scheduleMessage',dates.length?'':tab==='slots'?'현재 조건에 예약 가능한 일정이 없습니다.':'예약 또는 대기 배정된 미래 시간이 있는 진료일이 없습니다.');drawCalendar();drawDay();
  }catch(e){if(token===book.scheduleToken)bmsg('scheduleMessage',e.message);}
}
function changeMonth(n){if(!book.month)return;const [y,m]=book.month.split('-').map(Number);const d=new Date(Date.UTC(y,m-1+n,1));book.month=`${d.getUTCFullYear()}-${String(d.getUTCMonth()+1).padStart(2,'0')}`;if(book.selectedDate&&!book.selectedDate.startsWith(book.month)){book.selectedDate=null;book.selectedSlot=null;}drawCalendar();drawDay();}
function drawCalendar(){if(!book.month)return;const [y,m]=book.month.split('-').map(Number),root=$b('calendarDays');root.replaceChildren();bmsg('calendarMonth',`${y}년 ${m}월`);for(const day of ['일','월','화','수','목','금','토'])root.append(text('div',day,'cal-label'));const offset=new Date(Date.UTC(y,m-1,1)).getUTCDay();for(let i=0;i<offset;i++)root.append(document.createElement('span'));const max=new Date(Date.UTC(y,m,0)).getUTCDate();for(let d=1;d<=max;d++){const date=`${book.month}-${String(d).padStart(2,'0')}`;const w=book.waits.find(x=>x.date===date);const active=book.calendarTab==='slots'?book.slots.some(x=>x.date===date):!!w&&w.open_count>0;const b=bbutton(String(d),()=>{book.selectedDate=date;book.selectedSlot=null;drawCalendar();drawDay();},`cal-day ${active?(book.calendarTab==='slots'?'available':'waiting'):''} ${book.selectedDate===date?'selected':''}`);b.disabled=!active;if(w)b.append(text('small',w.open_count===0?'신청 불가':`${w.open_count}개 시간`));root.append(b);}}
function drawDay(){
  const root=$b('selectedDayInfo'),next=$b('scheduleNext');root.replaceChildren();next.disabled=true;
  if(!book.selectedDate){root.append(text('p','날짜를 선택해 주세요.','booking-note'));next.textContent='날짜를 선택해 주세요';return;}
  root.append(text('strong',book.selectedDate));
  if(book.calendarTab==='wait'){
    const w=book.waits.find(x=>x.date===book.selectedDate);next.classList.add('wait-primary');
    if(!w){next.textContent='대기 날짜를 선택해 주세요';return;}
    root.append(text('p','대기 신청 가능한 시간','wait-time-title'));
    const times=document.createElement('div');times.className='wait-time-grid';
    for(const s of w.slots){
      const btn=bbutton(s.time,()=>{book.selectedSlot=s;drawDay();},`wait-time-choice ${book.selectedSlot?.id===s.id?'active':''}`);
      btn.disabled=!s.eligible;
      btn.append(text('small',s.own_booking?'내 예약':s.own_wait?'신청 완료':s.count>=3?'마감':`${s.count}/3명`));
      times.append(btn);
    }
    root.append(times);
    const s=w.slots.find(x=>x.id===book.selectedSlot?.id&&x.eligible);
    if(!s){next.textContent='대기할 시간을 선택해 주세요';root.append(text('p','원하는 시간 버튼을 먼저 선택하세요.','booking-note'));return;}
    const panel=document.createElement('div');panel.className='wait-slot-panel';
    panel.append(text('strong',`${s.time} 대기 현황 · 현재 ${s.count}/3명`));
    const a=document.createElement('div');a.className='wait-position-grid';
    for(let i=1;i<=3;i++)a.append(text('span',`${i}번째 대기`,`wait-queue-slot ${i<=s.count?'occupied':i===s.count+1?'mine':'later'}`));
    panel.append(a,text('p',`신청 시 ${s.count+1}번째 대기로 등록됩니다. 선택한 시간에 취소 자리가 생기면 순서대로 안내합니다.`,'booking-note'));
    root.append(panel);next.disabled=false;next.textContent=`${s.date} ${s.time} 대기 신청`;return;
  }
  next.classList.remove('wait-primary');const a=document.createElement('div');a.className='booking-actions';
  for(const s of book.slots.filter(x=>x.date===book.selectedDate))a.append(bbutton(s.time,()=>{book.selectedSlot=s;drawDay();},`slot-choice ${book.selectedSlot?.id===s.id?'active':''}`));root.append(a);
  next.disabled=!book.selectedSlot;next.textContent=book.selectedSlot?`${slotLabel(book.selectedSlot)} 예약 확인`:'시간을 선택해 주세요';
}

function showConfirm(){if(book.calendarTab==='wait'){if(!book.selectedSlot){bmsg('scheduleMessage','대기할 시간을 선택하세요.');return;}beginWait();return;}if(!book.selectedSlot||!book.field||!book.standard){bmsg('scheduleMessage','진료 분야와 시간을 선택하세요.');return;}displayInfo($b('confirmInfo'),[['일시',slotLabel(book.selectedSlot)],['병원',hospitalFor(book.professor)?.name],['교수',book.professor.name],['선택 분야',book.fieldLabel],['환자',`${book.member.name} (${book.member.id})`],['진료의뢰서',$b('prefReferral').value==='yes'?'있음':$b('prefReferral').value==='no'?'없음':'미선택']]);$b('referralNotice').hidden=$b('prefReferral').value!=='no';$b('confirmForm').reset();bmsg('confirmMessage');showScreen('confirm');}
function reservationInfo(root,r){displayInfo(root,[['예약번호',r.id],['일시',`${r.date} ${r.time}`],['병원',r.hospital_name],['진료과',r.department],['교수',r.professor_name],['선택 분야',r.field_name],['병원 환자번호',r.patient_number],['예약 상태',r.status],['예약한 날',r.created],['요청사항',r.notes||'없음']]);}
function routeFromReservation(r,from){book.routeReturn=from;openRouteFor({id:r.professor_id,name:r.professor_name,hospital_id:r.hospital_id,department:r.department});}
async function openDetail(rid){showScreen('resdetail');bmsg('detailMessage','조회 중...');$b('detailInfo').replaceChildren();$b('detailCancel').hidden=true;$b('detailRoute').disabled=true;try{const d=await bfetch('/api/reservations/'+encodeURIComponent(rid));book.detail=d.reservation;reservationInfo($b('detailInfo'),book.detail);$b('detailRoute').disabled=false;$b('detailCancel').hidden=book.detail.status!=='예약확정'||`${book.detail.date} ${book.detail.time}`<=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date());bmsg('detailMessage');}catch(e){bmsg('detailMessage',e.message);}}
function openCancel(r){book.cancelTarget=r;bmsg('cancelSummary',`${r.date} ${r.time} · ${r.professor_name} 교수`);bmsg('cancelMessage');$b('cancelDialog').showModal();}
async function initBooking(){
  $b('withdrawBtn').addEventListener('click',()=>{$b('withdrawForm').reset();bmsg('withdrawMessage');$b('withdrawDialog').showModal();});
  $b('withdrawClose').addEventListener('click',()=>$b('withdrawDialog').close());
  $b('withdrawForm').addEventListener('submit',async e=>{
    e.preventDefault();const btn=e.target.querySelector('[type=submit]');btn.disabled=true;bmsg('withdrawMessage','처리 중...');
    try{await bfetch('/api/auth/withdraw',formData(e.target));$b('withdrawDialog').close();e.target.reset();setMember(null);showScreen('login');bmsg('loginMessage','회원탈퇴가 완료되었습니다.');}
    catch(err){bmsg('withdrawMessage',err.message);}finally{btn.disabled=false;}
  });

  $b('waitGuideBtn').addEventListener('click',()=>$b('waitTab').click());
  document.querySelectorAll('[data-screen]').forEach(e=>e.addEventListener('click',()=>goBooking(e.dataset.screen)));
  $b('loginForm').addEventListener('submit',async e=>{e.preventDefault();const btn=e.target.querySelector('[type=submit]');btn.disabled=true;bmsg('loginMessage');try{const d=await bfetch('/api/auth/login',formData(e.target));setMember(d.member);e.target.reset();await goBooking('home');}catch(err){bmsg('loginMessage',err.message);}finally{btn.disabled=false;}});
  $b('signupForm').addEventListener('submit',async e=>{e.preventDefault();const b=formData(e.target);b.address=[b.address,b.detail_address].filter(Boolean).join(' | ');const btn=e.target.querySelector('[type=submit]');btn.disabled=true;bmsg('signupMessage');try{const d=await bfetch('/api/auth/register',b);setMember(d.member);e.target.reset();$b('signupAddressResults').replaceChildren();await goBooking('home');}catch(err){bmsg('signupMessage',err.message);}finally{btn.disabled=false;}});
  $b('signupSearch').addEventListener('click',async()=>{try{const d=await bfetch('/api/address-search?q='+encodeURIComponent($b('signupAddress').value));const root=$b('signupAddressResults');root.replaceChildren();for(const a of d.results)root.append(bbutton(a.address,()=>{$b('signupAddress').value=a.address;root.replaceChildren();}));if(!d.results.length)root.append(text('p','검색 결과 없음','booking-note'));}catch(e){bmsg('signupMessage',e.message);}});
  $b('logoutBtn').addEventListener('click',async()=>{try{await bfetch('/api/auth/logout',{});setMember(null);showScreen('login');}catch(e){bmsg('myMessage',e.message);}});
  $b('resultSort').addEventListener('change',e=>{book.sort=e.target.value;state.shown=5;renderRecommendations();});
  $b('slotTab').addEventListener('click',()=>{book.calendarTab='slots';reloadSchedule(null,true);});$b('waitTab').addEventListener('click',()=>{const preferred=book.selectedDate;book.calendarTab='wait';reloadSchedule(null,true,preferred);});$b('allSlots').addEventListener('change',()=>reloadSchedule(null,true));$b('monthPrev').addEventListener('click',()=>changeMonth(-1));$b('monthNext').addEventListener('click',()=>changeMonth(1));$b('scheduleBack').addEventListener('click',()=>{book.scheduleToken++;goBooking(book.scheduleReturn);});$b('scheduleNext').addEventListener('click',showConfirm);
  $b('confirmForm').addEventListener('submit',async e=>{e.preventDefault();const btn=e.target.querySelector('[type=submit]');btn.disabled=true;bmsg('confirmMessage','예약을 확인하고 있습니다...');try{const d=await bfetch('/api/reservations',{slot_id:book.selectedSlot.id,professor_id:book.professor.id,field_id:book.field,standard_code:book.standard,notes:formData(e.target).notes});book.completed=d.reservation;reservationInfo($b('doneInfo'),book.completed);showScreen('done');}catch(err){bmsg('confirmMessage',err.message);if(err.status===409){showScreen('schedule');await reloadSchedule(null,false);bmsg('scheduleMessage',err.message);}}finally{btn.disabled=false;}});
  $b('doneRoute').addEventListener('click',()=>routeFromReservation(book.completed,'done'));$b('detailRoute').addEventListener('click',()=>routeFromReservation(book.detail,'resdetail'));$b('detailBack').addEventListener('click',()=>goBooking('mypage'));$b('detailCancel').addEventListener('click',()=>openCancel(book.detail));
  $b('myTabs').querySelectorAll('button').forEach(e=>e.addEventListener('click',()=>{book.tab=e.dataset.tab;loadMy();}));$b('cancelClose').addEventListener('click',()=>$b('cancelDialog').close());$b('cancelConfirm').addEventListener('click',async()=>{const btn=$b('cancelConfirm');btn.disabled=true;try{await bfetch('/api/reservations/'+encodeURIComponent(book.cancelTarget.id)+'/cancel',{});$b('cancelDialog').close();await goBooking('mypage');}catch(e){bmsg('cancelMessage',e.message);}finally{btn.disabled=false;}});
  try{const d=await bfetch('/api/auth/me');setMember(d.member);await goBooking(d.member?'home':'login');}catch(e){showScreen('login');bmsg('loginMessage',e.message);}
}
document.addEventListener('DOMContentLoaded',initBooking);

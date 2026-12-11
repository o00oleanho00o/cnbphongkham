import {useCallback,useEffect,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,type Project} from "./types";
interface Reminder {id:string;title:string;project_title:string;remind_at:string;timezone:string;route:string;status:string;revision:number;route_valid:boolean;error_code:string|null;prepared_text:string|null;acknowledged_at:string|null}
interface Route {id:string;account:string;effective:boolean}
interface Result {reminders:Reminder[];has_more:boolean;worker_enabled:boolean;runtime:{last_tick_at:string;last_error_code:string|null}|null}
const labels:Record<string,string>={pending:'Chờ đến giờ',web_ready:'Đã đến hạn · xem trên Web',provider_sent:'Zalo đã nhận lệnh gửi',unknown:'Chưa xác định kết quả gửi',blocked:'Đang bị chặn',expired:'Quá giờ nhắc',canceled:'Đã hủy'};
const offsets:Record<string,string>={'Asia/Ho_Chi_Minh':'+07:00','Asia/Tokyo':'+09:00','UTC':'+00:00'};
const requestId=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
export function RemindersPage(){
 const [data,setData]=useState<Result|null>(null);const [projects,setProjects]=useState<Project[]>([]);const [routes,setRoutes]=useState<Route[]>([]);
 const [title,setTitle]=useState('');const [project,setProject]=useState('');const [day,setDay]=useState('');const [clockTime,setClockTime]=useState('');const [zone,setZone]=useState('Asia/Ho_Chi_Minh');const [formVersion,setFormVersion]=useState(0);
 const [route,setRoute]=useState('web');const [identity,setIdentity]=useState('');const [state,setState]=useState('');const [page,setPage]=useState(0);
 const [error,setError]=useState('');const [notice,setNotice]=useState('');const [busy,setBusy]=useState('');const [key,setKey]=useState(requestId);
 const load=useCallback(async()=>setData(await api.get<Result>(`${BASE}/reminders?state=${state}&page=${page}`)),[state,page]);
 useEffect(()=>{void load().catch(err=>setError(messageOf(err)));const timer=setInterval(()=>void load().catch(err=>setError(messageOf(err))),15000);return()=>clearInterval(timer);},[load]);
 useEffect(()=>{void api.get<{projects:Project[]}>(`${BASE}/projects`).then(r=>setProjects(r.projects.filter(p=>p.status==='active'))).catch(err=>setError(messageOf(err)));void api.get<{identities:Route[]}>(`${BASE}/owner-dm`).then(r=>setRoutes(r.identities)).catch(err=>setError(messageOf(err)));},[]);
 const create=async()=>{setBusy('create');setError('');setNotice('');try{
  const when=new Date(`${day}T${clockTime}${offsets[zone]}`);if(Number.isNaN(when.getTime()))throw new Error('Chọn ngày, giờ và múi giờ hợp lệ.');
  await api.post(`${BASE}/reminders`,{title,project_id:project,remind_at:when.toISOString(),timezone:zone,route,identity_id:route==='zalo'?identity:null,request_id:key});
  setNotice(`Đã đặt nhắc riêng lúc ${when.toLocaleString('vi-VN',{timeZone:zone})} (${zone}) qua ${route==='zalo'?'Zalo của bạn và lưu Web':'Web'}.`);setTitle('');setDay('');setClockTime('');setFormVersion(v=>v+1);setKey(requestId());setState('');setPage(0);await load();
 }catch(err){setError(messageOf(err));}finally{setBusy('');}};
 const cancel=async(row:Reminder)=>{setBusy(row.id);setError('');try{await api.post(`${BASE}/reminders/${row.id}/cancel`,{revision:row.revision});setNotice('Đã hủy nhắc chưa gửi.');await load();}catch(err){setError(messageOf(err));}finally{setBusy('');}};
 const acknowledge=async(row:Reminder)=>{setBusy(row.id);setError('');try{await api.post(`${BASE}/reminders/${row.id}/acknowledge`,{revision:row.revision});setNotice('Đã đánh dấu xem trên Web. Nhắc này được cất khỏi Hôm nay và vẫn còn trong lịch sử.');await load();}catch(err){setError(messageOf(err));}finally{setBusy('');}};
 const change=()=>setKey(requestId());
 const dayChanged=(value:string)=>{if(value!==day){setDay(value);change();}};
 const timeChanged=(value:string)=>{if(value!==clockTime){setClockTime(value);change();}};
 const workerReady=!!data?.worker_enabled&&!!data.runtime&&!data.runtime.last_error_code&&Date.now()-new Date(data.runtime.last_tick_at).getTime()<60000;
 return <div className="cnb-page space-y-4"><header className="cnb-header"><div><h1>Lịch & nhắc hẹn</h1><p className="cnb-muted">Nhắc riêng cho bạn · xem thời điểm và kết quả gửi thực tế.</p></div><ui.Button variant="secondary" onClick={()=>void load().catch(err=>setError(messageOf(err)))}>Làm mới</ui.Button></header>
 {error&&<div role="alert"><ui.Notice tone="danger">{error}</ui.Notice></div>}{notice&&<div role="status"><ui.Notice>{notice}</ui.Notice></div>}
 {data&&!data.worker_enabled&&<ui.Notice tone="warning">Server chưa bật bộ nhắc hẹn. Bạn có thể xem lịch cũ; chưa thể đặt nhắc mới.</ui.Notice>}
 {data?.worker_enabled&&!workerReady&&<ui.Notice tone="warning">Bộ nhắc hẹn chưa có nhịp hoạt động gần đây hoặc đang lỗi. Chưa thể đặt nhắc mới trên màn này; kiểm tra server rồi Làm mới.</ui.Notice>}
 <ui.Card title="Bạn muốn được nhắc việc gì?"><fieldset key={formVersion} disabled={!!busy} className="cnb-columns" style={{border:0,padding:0,minWidth:0}}><div className="space-y-3">
  <ui.Field label="Nội dung cần nhắc"><ui.Input value={title} maxLength={500} onChange={e=>{setTitle(e.target.value);change();}} placeholder="Ví dụ: chuẩn bị tài liệu họp"/></ui.Field>
  <ui.Field label="Lưu trong"><select value={project} onChange={e=>{setProject(e.target.value);change();}}><option value="">Cá nhân · không cần chọn dự án</option>{projects.map(p=><option key={p.id} value={p.id}>{p.title}</option>)}</select></ui.Field>
  <ui.Field label="Ngày nhắc"><ui.Input type="date" defaultValue="" onInput={e=>dayChanged(e.currentTarget.value)} onChange={e=>dayChanged(e.target.value)}/></ui.Field>
  <ui.Field label="Giờ nhắc"><ui.Input type="time" defaultValue="" step={60} onInput={e=>timeChanged(e.currentTarget.value)} onChange={e=>timeChanged(e.target.value)}/></ui.Field>
  <ui.Field label="Múi giờ"><select value={zone} onChange={e=>{setZone(e.target.value);change();}}><option value="Asia/Ho_Chi_Minh">Việt Nam (UTC+7)</option><option value="Asia/Tokyo">Nhật Bản (UTC+9)</option><option value="UTC">UTC</option></select></ui.Field>
 </div><div className="space-y-3"><ui.Field label="Nhận lời nhắc qua"><select value={route} onChange={e=>{setRoute(e.target.value);change();}}><option value="web">Web · mục Nhắc hẹn trong Hôm nay</option><option value="zalo">Chat Zalo riêng của bạn + lưu Web</option></select></ui.Field>
  {route==='zalo'&&<><ui.Field label="Tài khoản trợ lý gửi lời nhắc"><select value={identity} onChange={e=>{setIdentity(e.target.value);change();}}><option value="">Chọn tài khoản có chat riêng đã bật</option>{routes.map(r=><option key={r.id} value={r.id} disabled={!r.effective}>{r.account}{!r.effective?' · chưa bật quyền riêng':''}</option>)}</select></ui.Field><a className="cnb-link-button" href="#/p/cnb_assistant/profile">Xem quyền chat riêng</a></>}
  <p className="cnb-muted">Nhắc trên Web được lưu khi đến giờ để xem trong Hôm nay; chưa có thông báo đẩy trình duyệt. Zalo kiểm tra lại quyền trước gửi. Quá giờ hơn15phút sẽ chuyển Quá giờ nhắc để tránh gửi lời nhắc cũ sau sự cố.</p>
  <p className="cnb-muted">Có thể nhắn riêng trợ lý: “nhắc tôi sau10phút uống nước”. Ghi lịch công việc và đặt nhắc là hai thao tác riêng.</p>
  <ui.Button busy={busy==='create'} disabled={!!busy||!title.trim()||!day||!clockTime||!workerReady||(route==='zalo'&&!routes.some(r=>r.id===identity&&r.effective))} onClick={()=>void create()}>Đặt nhắc riêng</ui.Button>
 </div></fieldset></ui.Card>
 <ui.Card title="Các nhắc hẹn của bạn"><ui.Field label="Lọc trạng thái"><select value={state} onChange={e=>{setState(e.target.value);setPage(0);}}><option value="">Tất cả trạng thái</option>{Object.entries(labels).map(([id,label])=><option value={id} key={id}>{label}</option>)}</select></ui.Field>
  {!data?<p role="status">Đang tải nhắc hẹn…</p>:<div className="cnb-list">{data.reminders.length===0?<ui.Empty>Chưa có nhắc hẹn trong phạm vi này.</ui.Empty>:data.reminders.map(row=><div className="cnb-row" key={row.id}><div><strong>{row.title}</strong><small>{row.project_title} · {new Date(row.remind_at).toLocaleString('vi-VN',{timeZone:row.timezone})} ({row.timezone}) · {row.route==='zalo'?'Zalo riêng':'Web'}</small><p>{row.status==='pending'&&!row.route_valid?'Phạm vi hoặc quyền nhận đã đổi · cần kiểm tra lại':row.acknowledged_at?'Đã xem trên Web':labels[row.status]||row.status}</p>{row.status==='web_ready'&&<p>{row.prepared_text}</p>}{row.status==='unknown'&&<p className="cnb-muted">Kiểm tra chat Zalo trước khi tạo nhắc khác; hệ thống không tự gửi lại kết quả chưa xác định.</p>}{row.error_code&&<small>{row.error_code==='missed_window'?'Đã qua cửa sổ15phút sau giờ nhắc.':row.error_code==='owner_access_changed'?'Quyền chat riêng đã thay đổi hoặc hết hạn.':'Kiểm tra quyền và trạng thái dự án.'}</small>}</div>{['web_ready','unknown','blocked','expired'].includes(row.status)&&!row.acknowledged_at&&<ui.Button variant="secondary" disabled={!!busy} busy={busy===row.id} onClick={()=>void acknowledge(row)}>Đã xem</ui.Button>}{['pending','blocked'].includes(row.status)&&<ui.Button variant="secondary" busy={busy===row.id} disabled={!!busy} onClick={()=>void cancel(row)}>Hủy nhắc</ui.Button>}</div>)}</div>}
  <div className="cnb-actions cnb-sublist"><ui.Button variant="secondary" disabled={page===0} onClick={()=>setPage(p=>p-1)}>Trang trước</ui.Button><span>Trang {page+1}</span><ui.Button variant="secondary" disabled={!data?.has_more} onClick={()=>setPage(p=>p+1)}>Trang sau</ui.Button></div>
 </ui.Card></div>;
}

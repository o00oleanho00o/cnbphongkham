import {useCallback,useEffect,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,type Project} from "./types";

interface Worker {configured_enabled:boolean;paused:boolean;revision:number;heartbeat_at:string|null;last_finished_at:string|null;last_processed:number;last_failed:number;last_error_code:string|null;poll_seconds:number}
interface EventItem {id:string;conversation_title:string;message_id:string;sender_name:string;source_at:string|null;received_at:string;processed_at:string|null;next_attempt_at:string;status:string;attempts:number;last_error:string|null;revision:number}
interface Activity {worker:Worker;events:EventItem[];has_more:boolean;counts:Record<string,number>;coverage:string}
interface Evidence {id:string;body:string;status:string;revision:number;attempt_history:{event_revision:number;outcome:string;error_code:string|null;finished_at:string}[];retry_history:{event_revision:number;reason:string;at:string}[]}
const localTime=(value:string|null)=>value?new Date(value).toLocaleString("vi-VN",{timeZone:"Asia/Ho_Chi_Minh"}):"Chưa biết";

export function ActivityPage({project,onChanged}:{project:Project;onChanged:()=>void}) {
  const [data,setData]=useState<Activity|null>(null);const [selected,setSelected]=useState<Evidence|null>(null);
  const [state,setState]=useState("");const [page,setPage]=useState(0);const [reason,setReason]=useState("");
  const [error,setError]=useState("");const [notice,setNotice]=useState("");const [loading,setLoading]=useState(true);const [busy,setBusy]=useState("");
  const base=`${BASE}/projects/${project.id}`;
  const load=useCallback(async()=>{
    setLoading(true);
    try{setData(await api.get<Activity>(`${base}/activity?state=${state}&page=${page}`));}
    catch(err){setError(messageOf(err));}finally{setLoading(false);}
  },[base,state,page]);
  useEffect(()=>{setSelected(null);void load();},[load]);
  const pause=async()=>{
    if(!data)return;setBusy("worker");setError("");setNotice("");
    try{await api.patch(`${BASE}/processing/settings`,{revision:data.worker.revision,paused:!data.worker.paused});await load();setNotice("Đã lưu điều khiển tự động cho toàn workspace. Listen vẫn do Channels kiểm soát.");}
    catch(err){setError(messageOf(err));await load();}finally{setBusy("");}
  };
  const run=async()=>{
    setBusy("run");setError("");setNotice("");setSelected(null);
    try{const result=await api.post<{processed:number;handled:number;failed:number}>(`${BASE}/ingress/process?project_id=${project.id}`);setNotice(`Đã xét ${result.handled} event; xử lý ${result.processed}, lỗi ${result.failed}.`);await load();onChanged();}
    catch(err){setError(messageOf(err));}finally{setBusy("");}
  };
  const preview=async(id:string)=>{
    setBusy(id);setError("");setSelected(null);
    try{setSelected(await api.get<Evidence>(`${base}/events/${id}`));}
    catch(err){setError(messageOf(err));}finally{setBusy("");}
  };
  const retry=async(item:EventItem)=>{
    setBusy(item.id);setError("");setNotice("");setSelected(null);
    try{await api.post(`${base}/events/${item.id}/retry`,{revision:item.revision,reason:reason.trim()});setNotice("Đã đưa event về pending; chưa xác nhận xử lý thành công.");setReason("");await load();onChanged();}
    catch(err){setError(messageOf(err));await load();}finally{setBusy("");}
  };
  return <div className="space-y-4">
    {error&&<div role="alert"><ui.Notice tone="danger">{error}</ui.Notice></div>}{notice&&<div role="status"><ui.Notice>{notice}</ui.Notice></div>}
    <ui.Card title="Activity · xử lý nền" aside={<ui.Button variant="secondary" disabled={loading||!!busy} onClick={()=>{setError("");setSelected(null);void load();}}>Làm mới Activity</ui.Button>}>
      {loading&&!data?<p role="status">Đang tải trạng thái thực tế…</p>:data&&<>
        <p>Tự động: {data.worker.configured_enabled?(data.worker.paused?"Tạm dừng":"Đã bật trong cấu hình"):"Đang tắt trong cấu hình plugin"}. Tick mỗi {data.worker.poll_seconds} giây, mỗi lượt tối đa 30 event và khoảng 5 giây. Không gọi model hoặc gửi tin.</p>
        <p className="cnb-muted">Điều khiển tự động áp dụng toàn workspace. “Xử lý ngay” chỉ chạy project hiện tại và vẫn dùng được khi tự động tạm dừng.</p>
        <div className="cnb-actions"><ui.Button variant="secondary" disabled={!!busy||!data.worker.configured_enabled} busy={busy==="worker"} onClick={()=>void pause()}>{data.worker.paused?"Tiếp tục tự động":"Tạm dừng tự động"}</ui.Button><ui.Button disabled={!!busy} busy={busy==="run"} onClick={()=>void run()}>Xử lý ngay project</ui.Button></div>
        <p className="cnb-muted">Nhịp gần nhất: {localTime(data.worker.heartbeat_at)} · Lượt toàn workspace gần nhất: {data.worker.last_processed} xử lý / {data.worker.last_failed} lỗi.{data.worker.last_error_code?` Mã lỗi: ${data.worker.last_error_code}.`:""}</p>
        <ui.Notice>{data.coverage}</ui.Notice>
        <div className="cnb-grid cnb-sublist">{[["Chờ xử lý","pending"],["Đã xử lý","processed"],["Cần review","review"],["Dead-letter","dead_letter"]].map(([label,key])=><div className="cnb-metric" key={key}><span>{label}</span><strong>{data.counts[key!]||0}</strong></div>)}</div>
      </>}
    </ui.Card>
    <ui.Card title="Sự kiện trong project" aside={<select aria-label="Lọc trạng thái event" value={state} onChange={e=>{setState(e.target.value);setPage(0);}}><option value="">Tất cả</option><option value="pending">Chờ xử lý</option><option value="processed">Đã xử lý</option><option value="review">Cần review</option><option value="dead_letter">Dead-letter</option></select>}>
      <ui.Field label="Lý do thử lại" hint="Cần sửa nguyên nhân và kiểm tra listen/retention trước khi retry."><ui.Input value={reason} onChange={e=>setReason(e.target.value)} maxLength={2000}/></ui.Field>
      {loading?<p role="status">Đang tải event…</p>:<div className="cnb-list cnb-sublist">{!data?.events.length?<ui.Empty>Không có sự kiện trong bộ lọc này.</ui.Empty>:data.events.map(item=><div className="cnb-row" key={item.id}><div><strong>{item.conversation_title||item.message_id}</strong><small>{item.status} · lần thử {item.attempts} · v{item.revision} · {item.sender_name||"Người gửi chưa xác minh"}</small><small>Nguồn: {localTime(item.source_at)} · Nhận: {localTime(item.received_at)}</small>{item.status==="pending"&&item.last_error&&<small>Chờ thử lại sau {localTime(item.next_attempt_at)}</small>}{item.last_error&&<small>Mã lỗi: {item.last_error}</small>}</div><div className="cnb-actions"><ui.Button variant="secondary" disabled={!!busy} onClick={()=>void preview(item.id)}>Xem evidence</ui.Button>{["dead_letter","review"].includes(item.status)&&<ui.Button disabled={!!busy||!reason.trim()} busy={busy===item.id} onClick={()=>void retry(item)}>Thử lại</ui.Button>}</div></div>)}</div>}
      <div className="cnb-actions cnb-sublist"><ui.Button variant="secondary" disabled={loading||page===0} onClick={()=>setPage(p=>p-1)}>Trang trước</ui.Button><ui.Button variant="secondary" disabled={loading||!data?.has_more} onClick={()=>setPage(p=>p+1)}>Trang sau</ui.Button></div>
    </ui.Card>
    {selected&&<ui.Card title="Evidence gốc · owner riêng tư"><pre className="cnb-report-body">{selected.body}</pre><h3>Lượt xử lý · 30 gần nhất</h3>{selected.attempt_history.length===0?<p>Chưa có lượt xử lý được ghi.</p>:selected.attempt_history.map(a=><p className="cnb-muted" key={a.event_revision}>v{a.event_revision} · {a.outcome} · {a.error_code||"Không lỗi"} · {localTime(a.finished_at)}</p>)}{selected.retry_history.map(r=><p className="cnb-muted" key={r.event_revision}>Owner retry v{r.event_revision}: {r.reason} · {localTime(r.at)}</p>)}</ui.Card>}
  </div>;
}

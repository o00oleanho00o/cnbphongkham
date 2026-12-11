import {useCallback,useEffect,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,type Project} from "./types";
import {ProjectBrief} from "./project-brief";

interface Report {id:string;period:string;status:string;revision:number;generated_at:string;body?:string}
const today = () => new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Ho_Chi_Minh",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());

export function ReportsPage({project,projects,onNavigate}:{project?:Project;projects:Project[];onNavigate:(view:string,project?:string)=>void}) {
  const [reports,setReports]=useState<Report[]>([]);
  const [selected,setSelected]=useState<Report|null>(null);
  const [period,setPeriod]=useState(`daily:${today()}`);
  const [page,setPage]=useState(0);
  const [more,setMore]=useState(false);
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const base=project?`${BASE}/projects/${project.id}/reports`:'';
  const load=useCallback(async()=>{
    if(!base){setReports([]);setSelected(null);setLoading(false);return;}
    setLoading(true);
    try {const result=await api.get<{reports:Report[];has_more:boolean}>(`${base}?page=${page}`);setReports(result.reports);setMore(result.has_more);}
    catch(err){setError(messageOf(err));}finally{setLoading(false);}
  },[base,page]);
  useEffect(()=>{void load();},[load]);
  const read=async(id:string)=>{
    setSelected(null);setBusy(true);setError("");
    try{setSelected(await api.get<Report>(`${base}/${id}`));}
    catch(err){setError(messageOf(err));await load();}finally{setBusy(false);}
  };
  const generate=async(value:string)=>{
    setSelected(null);setBusy(true);setError("");
    try{const result=await api.post<{id:string}>(base,{period:value});await load();setSelected(await api.get<Report>(`${base}/${result.id}`));}
    catch(err){setError(messageOf(err));}finally{setBusy(false);}
  };
  return <div className="space-y-4"><ProjectBrief projects={projects} projectId={project?.id} onNavigate={onNavigate}/>{!project?<ui.Card title="Bản chụp báo cáo riêng"><p>Để lưu hoặc đọc bản chụp của một dự án, chọn dự án ở thanh phía trên. Bạn vẫn có thể so sánh nhiều dự án ở phần trên.</p></ui.Card>:<><ui.Card title="Bản chụp báo cáo riêng">
    {error&&<div role="alert"><ui.Notice tone="danger">{error}</ui.Notice></div>}
    <ui.Notice>Tổng hợp việc, yêu cầu và cam kết hiện đang mở; lưu riêng cho bạn. Tên kỳ là nhãn lưu bản chụp, chưa lọc hoạt động phát sinh trong tuần/tháng. Khi dữ liệu thay đổi, cần tạo lại; chưa yêu cầu gửi Zalo.</ui.Notice>
    <form className="cnb-create-row cnb-sublist" onSubmit={e=>{e.preventDefault();void generate(period);}}>
      <ui.Field label="Kỳ báo cáo" hint="Ví dụ daily:2026-12-11"><ui.Input value={period} onChange={e=>setPeriod(e.target.value)} maxLength={80} pattern="[A-Za-z0-9:._-]+" required/></ui.Field>
      <ui.Button type="submit" busy={busy} disabled={loading||!period.trim()}>Tạo báo cáo</ui.Button>
    </form>
    {loading?<p role="status">Đang tải báo cáo…</p>:<div className="cnb-list cnb-sublist">{reports.length===0?<ui.Empty>Chưa có báo cáo trong kỳ này.</ui.Empty>:reports.map(r=><div className="cnb-row" key={r.id}><div><strong>{r.period}</strong><small>{r.status==="private"?"Riêng tư":"Dữ liệu đã đổi · cần tạo lại"} · v{r.revision} · {new Date(r.generated_at).toLocaleString("vi-VN",{timeZone:"Asia/Ho_Chi_Minh"})}</small></div><ui.Button variant="secondary" disabled={busy} onClick={()=>void(r.status==="private"?read(r.id):generate(r.period))}>{r.status==="private"?"Đọc":"Tạo lại"}</ui.Button></div>)}</div>}
    <div className="cnb-actions cnb-sublist"><ui.Button variant="secondary" disabled={loading||page===0} onClick={()=>{setSelected(null);setPage(p=>p-1);}}>Trang trước</ui.Button><ui.Button variant="secondary" disabled={loading||!more} onClick={()=>{setSelected(null);setPage(p=>p+1);}}>Trang sau</ui.Button></div>
  </ui.Card>{selected&&<ui.Card title={selected.period}><pre className="cnb-report-body">{selected.body}</pre></ui.Card>}</>}</div>;
}

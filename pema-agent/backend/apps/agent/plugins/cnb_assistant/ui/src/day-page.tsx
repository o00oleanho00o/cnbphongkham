import {useCallback,useEffect,useRef,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,taskLabels,type Counts} from "./types";
import {ReminderSummary} from "./reminder-summary";

interface DayTask {id:string;project_id:string;title:string;state:string;due_at:string|null;project_title:string;assignee_name:string|null;timezone:string}
interface DayData {tasks:DayTask[];counts:Counts;has_more:boolean;page:number}
export function DayPage({projectId,onNavigate}:{projectId:string;onNavigate:(tab:string,project?:string,taskId?:string)=>void}){
  const [data,setData]=useState<DayData|null>(null);const [error,setError]=useState("");const [loading,setLoading]=useState(true);const [page,setPage]=useState(0);const version=useRef(0);
  const load=useCallback(async()=>{
    const current=++version.current;setLoading(true);setError("");
    try{const result=await api.get<DayData>(`${BASE}/day?project_id=${encodeURIComponent(projectId)}&page=${page}`);if(current===version.current)setData(result);}
    catch(err){if(current===version.current)setError(messageOf(err));}
    finally{if(current===version.current)setLoading(false);}
  },[projectId,page]);
  useEffect(()=>{void load();return()=>{version.current++;};},[load]);
  return <div className="space-y-4">
    <div className="cnb-actions"><ui.Button variant="secondary" disabled={loading} onClick={()=>void load()}>Tải lại Hôm nay</ui.Button></div>
    {loading?<p role="status">Đang tổng hợp công việc…</p>:error?<div><ui.Notice tone="danger">{error}</ui.Notice><ui.Button variant="secondary" onClick={()=>void load()}>Thử tải lại Hôm nay</ui.Button></div>:data&&<>
      <div className="cnb-grid">{[["Dự án đang hoạt động",data.counts.projects,"projects"],["Công việc chưa hoàn tất",data.counts.open_tasks,"work"],["Mục cần duyệt",data.counts.inbox,"inbox"],["Tin cần xử lý",data.counts.pending_events,"activity"]].map(([label,value,tab])=><button type="button" className="cnb-summary-card" key={String(tab)} onClick={()=>onNavigate(String(tab))}><span>{label}</span><strong>{value}</strong><small>{projectId?"Trong dự án đang chọn":"Toàn workspace · chọn dự án để mở chi tiết"}</small></button>)}</div>
      <ui.Card title="Việc cần chú ý" aside={<ui.Button onClick={()=>onNavigate("work")}>Mở công việc</ui.Button>}>
        <p className="cnb-muted">{projectId?"Dự án đang chọn":"Tất cả dự án đang hoạt động"} · Ưu tiên việc chờ xác nhận, sau đó theo hạn. Bao gồm việc tạm hoãn chưa hoàn tất.</p>
        <div className="cnb-list">{data.tasks.length===0?<ui.Empty>Chưa có việc chưa hoàn tất trong phạm vi này. Bấm Mở công việc để tạo và theo dõi.</ui.Empty>:data.tasks.map(t=><button className="cnb-row cnb-row-button" type="button" key={t.id} onClick={()=>onNavigate("work",t.project_id,t.id)}><div><strong>{t.title}</strong><small>{t.project_title} · {taskLabels[t.state]}{t.assignee_name?` · ${t.assignee_name}`:""}</small><small>Mở đúng công việc →</small></div><span>{t.due_at?`${new Date(t.due_at).toLocaleString("vi-VN",{timeZone:t.timezone})} · ${t.timezone}`:"Chưa đặt hạn"}</span></button>)}</div>
        <div className="cnb-actions cnb-sublist"><ui.Button variant="secondary" disabled={page===0} onClick={()=>setPage(p=>p-1)}>Trang việc trước</ui.Button><span>Trang {page+1} · {data.tasks.length} / {data.counts.open_tasks} việc chưa hoàn tất</span><ui.Button variant="secondary" disabled={!data.has_more} onClick={()=>setPage(p=>p+1)}>Trang việc sau</ui.Button></div>
      </ui.Card>
    </>}
    <ReminderSummary projectId={projectId}/>
    <ui.Card title="Bắt đầu một luồng làm việc"><div className="cnb-journeys">{[["projects","Dự án","Tạo hoặc mở dự án để làm việc."],["settings","Chủ & trợ lý","Hồ sơ chung, vai trò, giọng điệu và chat Zalo riêng."],["channels","Nhóm Zalo","Chọn nhóm, quyền tiếp nhận và trả lời."],["context","Tài liệu & tri thức","Tải tài liệu để hỏi riêng ngay; xác nhận các ý quan trọng khi cần."],["chat","Chat với trợ lý","Thảo luận riêng về tài liệu và công việc trong dự án."],["people","Con người","Chọn nick từ danh bạ hoặc nhóm, kiểm tra UID rồi liên kết danh tính."]].map(([tab,title,body])=><button key={tab} type="button" onClick={()=>onNavigate(tab!)}><strong>{title}</strong><span>{body}</span></button>)}</div></ui.Card>
  </div>;
}

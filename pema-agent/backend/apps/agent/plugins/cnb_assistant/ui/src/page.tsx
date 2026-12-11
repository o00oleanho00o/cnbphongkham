import {useCallback,useEffect,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,type Counts,type Project} from "./types";
import {ContextPage} from "./context";
import {MemoryPage} from "./memory-page";
import {WorkPage} from "./work-page";
import {PeoplePage} from "./people-page";
import {ChatPage} from "./chat-page";
import {InboxPage} from "./inbox-page";
import {ReportsPage} from "./reports-page";
import {ChannelsPage} from "./channels-page";
import {ZaloPage} from "./zalo-accounts";
import {ActivityPage} from "./activity-page";

const tabs = [{id:"day",label:"My Day"},{id:"inbox",label:"Action Inbox"},{id:"chat",label:"AI Chat"},{id:"context",label:"Context Studio"},{id:"memory",label:"Memory Explorer"},{id:"work",label:"Công việc"},{id:"reports",label:"Reports"},{id:"channels",label:"Channels"},{id:"people",label:"People & Identity"},{id:"activity",label:"Activity"}] as const;

export function CnbPage() {
  const [projects,setProjects]=useState<Project[]>([]);
  const [counts,setCounts]=useState<Counts|null>(null);
  const [projectId,setProjectId]=useState("");
  const [tab,setTab]=useState("day");
  const [title,setTitle]=useState("");
  const [retention,setRetention]=useState("30");
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const load=useCallback(async()=>{
    try {
      const [p,c]=await Promise.all([api.get<{projects:Project[]}>(`${BASE}/projects`),api.get<Counts>(`${BASE}/dashboard`)]);
      setProjects(p.projects);setCounts(c);
    } catch(err){setError(messageOf(err));}
  },[]);
  useEffect(()=>{void load();},[load]);
  const create=async()=>{
    setBusy(true);setError("");
    try {const p=await api.post<{id:string}>(`${BASE}/projects`,{title:title.trim(),retention_days:retention?Number(retention):null});setTitle("");setProjectId(p.id);await load();}
    catch(err){setError(messageOf(err));}finally{setBusy(false);}
  };
  const active=projects.find(p=>p.id===projectId);
  return <div className="cnb-page space-y-4">
    <header className="cnb-header"><div><p className="cnb-eyebrow">PRIVATE OWNER WORKSPACE</p><h1>CNB Assistant</h1><p className="cnb-muted">Điều phối công việc từ bằng chứng. Asia/Ho_Chi_Minh.</p></div><div className="cnb-actions"><ui.Button onClick={()=>setTab("zalo")}>Tài khoản Zalo</ui.Button><ui.Button variant="secondary" onClick={()=>void load()}>Làm mới</ui.Button></div></header>
    {error&&<ui.Notice tone="danger">{error}</ui.Notice>}
    <div className="cnb-scope"><label htmlFor="cnb-scope">Project đang làm việc</label><select id="cnb-scope" value={projectId} onChange={e=>setProjectId(e.target.value)}><option value="">Chọn project trước khi nhập hoặc sửa dữ liệu</option>{projects.map(p=><option key={p.id} value={p.id}>{p.title}</option>)}</select><span className="cnb-muted">Phạm vi riêng tư · chưa bật gửi Zalo</span></div>
    <nav className="cnb-tabs" aria-label="CNB Assistant">{tabs.map(t=><button key={t.id} type="button" aria-current={tab===t.id?"page":undefined} onClick={()=>setTab(t.id)}>{t.label}</button>)}</nav>
    {!counts&&<p role="status">Đang tải workspace…</p>}
    {tab==="day"&&<>
      {counts&&<div className="cnb-grid">{[["Project",counts.projects],["Sự kiện chờ",counts.pending_events],["Việc đang mở",counts.open_tasks],["Action Inbox",counts.inbox]].map(([label,value])=><ui.Card key={String(label)}><div className="cnb-metric"><span>{label}</span><strong>{value}</strong></div></ui.Card>)}</div>}
      <ui.Card title="Tạo project"><div className="cnb-form-row"><ui.Field label="Tên project"><ui.Input value={title} onChange={e=>setTitle(e.target.value)} maxLength={200}/></ui.Field><ui.Field label="Giữ nguồn bao nhiêu ngày" hint="Cần policy rõ trước khi thu dữ liệu live."><ui.Input type="number" min={1} max={3650} value={retention} onChange={e=>setRetention(e.target.value)}/></ui.Field><ui.Button busy={busy} disabled={!title.trim()||!retention} onClick={()=>void create()}>Tạo project</ui.Button></div></ui.Card>
      {active?<WorkPage key={active.id} project={active} compact onChanged={load}/>:<ui.Notice>Chọn hoặc tạo project để xem việc cần làm và nhập nguồn. Không tự chọn project từ nội dung tài liệu.</ui.Notice>}
    </>}
    {tab==="people"&&<PeoplePage/>}
    {tab==="zalo"&&<ZaloPage/>}
    {tab!=="day"&&tab!=="people"&&tab!=="zalo"&&!active&&<ui.Notice>Chọn project ở phía trên để tiếp tục.</ui.Notice>}
    {active&&tab==="context"&&<ContextPage key={active.id} project={active} onChanged={load}/>}
    {active&&tab==="inbox"&&<InboxPage key={active.id} project={active} onChanged={load}/>}
    {active&&tab==="chat"&&<ChatPage key={active.id} project={active}/>}
    {active&&tab==="memory"&&<MemoryPage key={active.id} project={active} onChanged={load}/>}
    {active&&tab==="work"&&<WorkPage key={active.id} project={active} onChanged={load}/>}
    {active&&tab==="reports"&&<ReportsPage key={active.id} project={active}/>}
    {active&&tab==="channels"&&<ChannelsPage key={active.id} project={active}/>}
    {active&&tab==="activity"&&<ActivityPage key={active.id} project={active} onChanged={load}/>}
  </div>;
}

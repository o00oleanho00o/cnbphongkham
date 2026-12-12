import {useCallback,useEffect,useRef,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,taskLabels,type Project,type Task} from "./types";
import {CommitmentsPanel} from "./commitments-panel";
import {PersonSelect} from "./person-select";

const deviceZone=Intl.DateTimeFormat().resolvedOptions().timeZone;
interface Change {revision:number;from_state:string;to_state:string;reason:string;at:string}

export function WorkPage({project,onChanged,compact=false,initialTaskId=''}:{project:Project;onChanged:()=>void;compact?:boolean;initialTaskId?:string}) {
  const [focusedTask,setFocusedTask]=useState(initialTaskId);
  const [tasks,setTasks]=useState<Task[]>([]);const [title,setTitle]=useState("");const [kind,setKind]=useState("owner");const [assignee,setAssignee]=useState("");const [due,setDue]=useState("");
  const [reason,setReason]=useState("");const [query,setQuery]=useState("");const [state,setState]=useState("");const [page,setPage]=useState(0);const [more,setMore]=useState(false);const [targets,setTargets]=useState<Record<string,string>>({});
  const [history,setHistory]=useState<Change[]|null>(null);const [historyTitle,setHistoryTitle]=useState("");const [error,setError]=useState("");const [busy,setBusy]=useState("");const [loading,setLoading]=useState(true);const request=useRef(0);
  const load=useCallback(async()=>{
    const current=++request.current;setLoading(true);
    try{const result=await api.get<{tasks:Task[];has_more:boolean}>(`${BASE}/tasks?project_id=${project.id}&page=${page}&q=${encodeURIComponent(query)}&state=${state}&task_id=${encodeURIComponent(focusedTask)}`);if(current===request.current){setTasks(result.tasks);setMore(result.has_more);}}
    catch(err){if(current===request.current)setError(messageOf(err));}finally{if(current===request.current)setLoading(false);}
  },[project.id,page,query,state,focusedTask]);
  useEffect(()=>{void load();return()=>{request.current++;};},[load]);
  const create=async()=>{
    setBusy("create");setError("");
    try{await api.post(`${BASE}/projects/${project.id}/tasks`,{title:title.trim(),kind,assignee_id:kind==="human"?(assignee||null):null,due_at:due?new Date(due).toISOString():null});setTitle("");setDue("");await load();onChanged();}
    catch(err){setError(messageOf(err));}finally{setBusy("");}
  };
  const transition=async(task:Task,target:string)=>{
    setBusy(task.id);setError("");
    try{await api.patch(`${BASE}/projects/${project.id}/tasks/${task.id}`,{revision:task.revision,state:target,reason:reason.trim()});setReason("");setHistory(null);setTargets(old=>{const updated={...old};delete updated[task.id];return updated;});await load();onChanged();}
    catch(err){setError(messageOf(err));await load();}finally{setBusy("");}
  };
  const timeline=async(task:Task)=>{
    setError("");try{setHistory((await api.get<{changes:Change[]}>(`${BASE}/projects/${project.id}/tasks/${task.id}/timeline`)).changes);setHistoryTitle(task.title);}catch(err){setError(messageOf(err));}
  };
  return <div className="space-y-4"><ui.Card title={compact?"Việc cần chú ý":"Công việc"} aside={<span className="cnb-muted">{compact?Math.min(6,tasks.length):tasks.length} task hiển thị</span>}>
    {error&&<div role="alert"><ui.Notice tone="danger">{error}</ui.Notice></div>}
    {focusedTask&&<ui.Notice>Đang mở đúng công việc từ Hôm nay. <ui.Button variant="secondary" onClick={()=>{setFocusedTask('');setPage(0);}}>Xem tất cả công việc</ui.Button></ui.Notice>}
    {!focusedTask&&<form className="cnb-chat" onSubmit={e=>{e.preventDefault();void create();}}>
      <div className="cnb-create-row"><ui.Input aria-label="Tên task mới" value={title} onChange={e=>setTitle(e.target.value)} placeholder="Task owner cần xử lý" maxLength={500} required/><ui.Button type="submit" busy={busy==="create"} disabled={!!busy||!title.trim()}>Tạo task</ui.Button></div>
      {!compact&&<div className="cnb-form-row"><ui.Field label="Loại task"><select value={kind} onChange={e=>setKind(e.target.value)}><option value="owner">Việc của owner</option><option value="human">Theo dõi người thực hiện</option></select></ui.Field>{kind==="human"&&<PersonSelect label="Người thực hiện" value={assignee} onChange={setAssignee}/>}<ui.Field label={`Hạn task · giờ thiết bị ${deviceZone}`} hint="Chưa rõ thì để trống. Không tự gửi giao việc."><ui.Input type="datetime-local" value={due} onChange={e=>setDue(e.target.value)}/></ui.Field></div>}
    </form>}
    <div className="cnb-form-row cnb-sublist">{!compact&&<><ui.Field label="Tìm task"><ui.Input disabled={!!focusedTask} value={query} onChange={e=>{setQuery(e.target.value);setPage(0);}} maxLength={200}/></ui.Field><ui.Field label="Lọc trạng thái task"><select disabled={!!focusedTask} value={state} onChange={e=>{setState(e.target.value);setPage(0);}}><option value="">Tất cả</option>{Object.entries(taskLabels).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></ui.Field></>}<ui.Field label="Lý do hoặc bằng chứng thay đổi task"><ui.Input value={reason} onChange={e=>setReason(e.target.value)} maxLength={2000} placeholder="Cần nhập trước khi báo xong, xác nhận hoặc đổi trạng thái"/></ui.Field></div>
    {loading?<p role="status">Đang tải task…</p>:<div className="cnb-list cnb-sublist">{tasks.length===0?<ui.Empty>{focusedTask?"Công việc không còn khả dụng trong dự án này. Bấm Xem tất cả công việc để kiểm tra lại.":"Chưa có task trong bộ lọc này."}</ui.Empty>:tasks.slice(0,compact?6:50).map(task=><div className="cnb-row" key={task.id}><div><strong>{task.title}</strong><small>{taskLabels[task.state]||task.state} · v{task.revision}{task.due_at?` · ${new Date(task.due_at).toLocaleString("vi-VN",{timeZone:project.timezone||"Asia/Ho_Chi_Minh"})} · ${project.timezone||"Asia/Ho_Chi_Minh"}`:" · Chưa đặt hạn"}{task.assignee_id?` · person ${task.assignee_id.slice(0,8)}`:""}</small></div><div className="cnb-actions">
      {task.allowed_transitions.includes("reported_done")&&<ui.Button disabled={!!busy||!reason.trim()} busy={busy===task.id} onClick={()=>void transition(task,"reported_done")}>Báo xong</ui.Button>}
      {task.allowed_transitions.includes("completed")&&<ui.Button disabled={!!busy||!reason.trim()} busy={busy===task.id} onClick={()=>void transition(task,"completed")}>Owner xác nhận</ui.Button>}
      {!compact&&<><select aria-label={`Chuyển trạng thái ${task.title}`} value={targets[task.id]||""} onChange={e=>setTargets(old=>({...old,[task.id]:e.target.value}))}><option value="">Trạng thái khác</option>{task.allowed_transitions.filter(s=>s!=="reported_done"&&s!=="completed").map(s=><option key={s} value={s}>{taskLabels[s]||s}</option>)}</select><ui.Button variant="secondary" disabled={!!busy||!reason.trim()||!targets[task.id]} onClick={()=>void transition(task,targets[task.id]!)}>Áp dụng</ui.Button><ui.Button variant="secondary" onClick={()=>void timeline(task)}>Lịch sử task</ui.Button></>}
    </div></div>)}</div>}
    {!compact&&!focusedTask&&<div className="cnb-actions cnb-sublist"><ui.Button variant="secondary" disabled={loading||page===0} onClick={()=>setPage(p=>p-1)}>Task trước</ui.Button><ui.Button variant="secondary" disabled={loading||!more} onClick={()=>setPage(p=>p+1)}>Task sau</ui.Button></div>}
    {history&&<div className="cnb-sublist"><h3>Lịch sử · {historyTitle}</h3>{history.length===0?<p>Chưa có thay đổi trạng thái.</p>:history.map(h=><p key={h.revision}>v{h.revision}: {taskLabels[h.from_state]} → {taskLabels[h.to_state]} · {h.reason}</p>)}</div>}
  </ui.Card>{!compact&&<CommitmentsPanel project={project} onChanged={onChanged}/>}</div>;
}

import {useEffect,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,type Project} from "./types";

interface Brief {id:string;title:string;as_of:string;open_tasks:number;overdue_unconfirmed:number;reported_done:number;waiting_tasks:number;tasks_without_due:number;requests_to_review:number;open_commitments:number;inbox_to_review:number;documents:number;last_received_at:string|null}
interface Result {projects:Brief[];basis:string}
const metrics: {key:keyof Brief;label:string}[]=[
 {key:'open_tasks',label:'Việc chưa xác nhận xong'},
 {key:'overdue_unconfirmed',label:'Quá hạn · chưa xác nhận xong'},
 {key:'reported_done',label:'Đã báo xong · chờ bạn duyệt'},
 {key:'waiting_tasks',label:'Việc đang chờ phản hồi'},
 {key:'tasks_without_due',label:'Việc chưa đặt hạn'},
 {key:'requests_to_review',label:'Yêu cầu cần xem'},
 {key:'open_commitments',label:'Cam kết chưa đóng'},
 {key:'inbox_to_review',label:'Mục cần bạn duyệt'},
 {key:'documents',label:'Tài liệu tham khảo đã lưu'},
];
const when=(value:string)=>new Date(value).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'});

export function ProjectBrief({projects,projectId='',onNavigate}:{projects:Project[];projectId?:string;onNavigate:(view:string,project?:string)=>void}){
 const active=projects.filter(p=>p.status==='active');
 const [chosen,setChosen]=useState<string[]>(projectId?[projectId]:[]);
 const [data,setData]=useState<Result|null>(null);const [busy,setBusy]=useState(false);const [error,setError]=useState('');
 useEffect(()=>{setChosen(projectId?[projectId]:[]);setData(null);setError('');},[projectId]);
 const choose=(id:string,checked:boolean)=>{setChosen(old=>checked?[...old,id]:old.filter(value=>value!==id));setData(null);setError('');};
 const load=async()=>{setBusy(true);setError('');setData(null);try{setData(await api.post<Result>(`${BASE}/project-briefs`,{project_ids:chosen}));}catch(err){setError(messageOf(err));}finally{setBusy(false);}};
 return <ui.Card title="Tình hình & so sánh dự án">
  <p className="cnb-muted">Chọn1–4 dự án để đối chiếu cùng tiêu chí từ dữ liệu đã lưu. Đây là ảnh chụp hiện tại; số việc không phải phần trăm tiến độ.</p>
  {error&&<div role="alert"><ui.Notice tone="danger">{error}</ui.Notice></div>}
  {active.length===0?<ui.Empty>Chưa có dự án đang hoạt động. Tạo dự án để bắt đầu theo dõi.</ui.Empty>:<fieldset disabled={busy} className="cnb-sublist" style={{border:0,padding:0,minWidth:0}}><legend>Chọn dự án cần xem</legend><div className="cnb-actions">{active.map(p=><label key={p.id} className="cnb-check"><input type="checkbox" checked={chosen.includes(p.id)} disabled={busy||(!chosen.includes(p.id)&&chosen.length>=4)} onChange={e=>choose(p.id,e.target.checked)}/>{p.title}</label>)}</div></fieldset>}
  <div className="cnb-actions cnb-sublist"><ui.Button disabled={busy||chosen.length===0} busy={busy} onClick={()=>void load()}>{chosen.length>1?'So sánh dự án':'Xem tình hình'}</ui.Button><span className="cnb-muted">Đã chọn {chosen.length}/4</span></div>
  {busy&&<p role="status">Đang tổng hợp dữ liệu thực của các dự án đã chọn…</p>}
  {data&&<><p className="cnb-muted cnb-sublist">Cập nhật lúc {when(data.projects[0]!.as_of)} · Giờ Việt Nam. Bấm xem lại để lấy số liệu mới.</p><div role="region" aria-label="Bảng đối chiếu dự án" tabIndex={0} className="cnb-table-scroll"><table className="cnb-comparison"><thead><tr><th scope="col">Cùng tiêu chí</th>{data.projects.map(p=><th scope="col" key={p.id}>{p.title}</th>)}</tr></thead><tbody>{metrics.map(metric=><tr key={metric.key}><th scope="row">{metric.label}</th>{data.projects.map(p=><td key={p.id}>{String(p[metric.key])}</td>)}</tr>)}<tr><th scope="row">Tin Zalo nhận gần nhất</th>{data.projects.map(p=><td key={p.id}>{p.last_received_at?when(p.last_received_at):'Chưa có tin được tiếp nhận'}</td>)}</tr></tbody></table></div><ui.Notice>{data.basis}</ui.Notice><div className="cnb-sublist cnb-list">{data.projects.map(p=><div className="cnb-row" key={p.id}><strong>{p.title}</strong><div className="cnb-actions"><ui.Button variant="secondary" onClick={()=>onNavigate('work',p.id)}>Xem công việc</ui.Button><ui.Button variant="secondary" onClick={()=>onNavigate('context',p.id)}>Mở tài liệu</ui.Button><ui.Button variant="secondary" onClick={()=>onNavigate('chat',p.id)}>Thảo luận riêng</ui.Button></div></div>)}</div></>}
 </ui.Card>;
}

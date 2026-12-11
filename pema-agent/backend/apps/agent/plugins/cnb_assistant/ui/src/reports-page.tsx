import {useCallback,useEffect,useState} from 'react';
import {api,ui} from './sdk';
import {BASE,messageOf,type Project,type Citation,type ReportRef} from './types';
import {ProjectBrief} from './project-brief';
import {ReportView,type SavedReport} from './report-view';
const today=(zone:string)=>new Intl.DateTimeFormat('en-CA',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
const periodLabel=(period:string)=>/^weekly:\d{4}-W\d{2}$/.test(period)?period.replace(/^weekly:(\d+)-W(\d+)$/,'Tuần $2/$1'):/^daily:\d{4}-\d{2}-\d{2}$/.test(period)?period.replace(/^daily:(\d+)-(\d+)-(\d+)$/,'Ngày $3/$2/$1'):/^monthly:\d{4}-\d{2}$/.test(period)?period.replace(/^monthly:(\d+)-(\d+)$/,'Tháng $2/$1'):'Tình hình hiện tại';
export function ReportsPage({project,projects,onNavigate,onOpenSource,initialReport}:{project?:Project;projects:Project[];onNavigate:(view:string,project?:string)=>void;onOpenSource?:(citation:Citation)=>void;initialReport?:ReportRef|null}){
 const zone=project?.timezone||'Asia/Ho_Chi_Minh';
 const [reports,setReports]=useState<SavedReport[]>([]);const [selected,setSelected]=useState<SavedReport|null>(null);
 const [kind,setKind]=useState('weekly');const [dateSeed,setDateSeed]=useState(()=>today(zone));const [anchor,setAnchor]=useState(()=>today(zone));const [dateKey,setDateKey]=useState(0);
 const [page,setPage]=useState(0);const [more,setMore]=useState(false);const [loading,setLoading]=useState(true);const [busy,setBusy]=useState(false);const [error,setError]=useState('');
 const base=project?`${BASE}/projects/${project.id}/reports`:'';
 const load=useCallback(async(atPage=page)=>{if(!base){setReports([]);setSelected(null);setLoading(false);return;}setLoading(true);try{const result=await api.get<{reports:SavedReport[];has_more:boolean}>(`${base}?page=${atPage}`);setReports(result.reports);setMore(result.has_more);}catch(err){setError(messageOf(err));}finally{setLoading(false);}},[base,page]);
 useEffect(()=>{void load();},[load]);
 const read=async(id:string,revision?:number)=>{setSelected(null);setBusy(true);setError('');try{setSelected(await api.get<SavedReport>(`${base}/${id}${revision?`?revision=${revision}`:''}`));}catch(err){setError(messageOf(err));await load();}finally{setBusy(false);}};
 useEffect(()=>{if(initialReport&&initialReport.project_id===project?.id&&base)void read(initialReport.id,initialReport.revision);},[initialReport?.id,initialReport?.revision,base]);
 const generate=async(values:Record<string,unknown>)=>{setSelected(null);setBusy(true);setError('');try{const result=await api.post<{id:string}>(base,values);setPage(0);await load(0);setSelected(await api.get<SavedReport>(`${base}/${result.id}`));}catch(err){setError(messageOf(err));}finally{setBusy(false);}};
 const resetDate=()=>{const value=today(zone);setDateSeed(value);setAnchor(value);setDateKey(key=>key+1);};
 return <div className="space-y-4"><a className="cnb-link-button" href="#/p/cnb_assistant/digests">Đặt lịch báo cáo riêng và xem lịch sử</a><ProjectBrief projects={projects} projectId={project?.id} onNavigate={onNavigate}/>{!project?<ui.Card title="Báo cáo riêng theo kỳ"><p>Chọn dự án ở thanh phía trên để tạo và đọc báo cáo. Phần so sánh nhiều dự án vẫn dùng được ở trên.</p></ui.Card>:<><ui.Card title="Tạo báo cáo riêng">
 {error&&<div role="alert"><ui.Notice tone="danger">{error}</ui.Notice></div>}
 <ui.Notice>Hoạt động trong ngày/tuần/tháng được lọc theo kỳ thật và tách khỏi việc hiện còn cần chú ý. Tuần tính từ thứ Hai đến hết Chủ nhật theo múi giờ dự án. Bản riêng được lưu trên Web.</ui.Notice>
 <form className="cnb-create-row cnb-sublist" onSubmit={e=>{e.preventDefault();void generate({kind,...(kind==='snapshot'?{}:{anchor_date:anchor}),refresh:true});}}>
  <ui.Field label="Loại báo cáo"><select value={kind} disabled={busy} onChange={e=>setKind(e.target.value)}><option value="snapshot">Tình hình hiện tại</option><option value="daily">Theo ngày</option><option value="weekly">Theo tuần</option><option value="monthly">Theo tháng</option></select></ui.Field>
  <div hidden={kind==='snapshot'}><ui.Field label="Ngày trong kỳ muốn xem" hint={`Chọn một ngày thuộc kỳ cần báo cáo · ${zone}`}><ui.Input key={dateKey} type="date" defaultValue={dateSeed} disabled={busy||kind==='snapshot'} onInput={e=>setAnchor(e.currentTarget.value)} onChange={e=>setAnchor(e.target.value)}/></ui.Field></div>
  {kind!=='snapshot'&&<ui.Button variant="secondary" disabled={busy} onClick={resetDate}>Hôm nay</ui.Button>}
  <ui.Button type="submit" busy={busy} disabled={loading||busy||(kind!=='snapshot'&&!anchor)}>Tạo báo cáo</ui.Button>
 </form>
 {loading?<p role="status">Đang tải báo cáo…</p>:<div className="cnb-list cnb-sublist">{reports.length===0?<ui.Empty>Chưa có báo cáo được lưu cho dự án này.</ui.Empty>:reports.map(report=><div className="cnb-row" key={report.id}><div><strong>{report.label||periodLabel(report.period)}</strong><small>{report.status==='private'?'Riêng tư':'Dữ liệu đã đổi · cần tạo lại'} · Phiên bản {report.revision} · {new Date(report.generated_at).toLocaleString('vi-VN',{timeZone:zone})}</small></div><ui.Button variant="secondary" disabled={busy} onClick={()=>void(report.status==='private'?read(report.id):report.digest_run_id?(window.location.hash='/p/cnb_assistant/digests'):generate({period:report.period,refresh:true}))}>{report.status==='private'?'Đọc':report.digest_run_id?'Mở lịch báo cáo':'Tạo lại'}</ui.Button></div>)}</div>}
 <div className="cnb-actions cnb-sublist"><ui.Button variant="secondary" disabled={busy||loading||page===0} onClick={()=>{setSelected(null);setPage(value=>value-1);}}>Trang trước</ui.Button><ui.Button variant="secondary" disabled={busy||loading||!more} onClick={()=>{setSelected(null);setPage(value=>value+1);}}>Trang sau</ui.Button></div>
 </ui.Card>{selected&&<ReportView report={selected} onNavigate={onNavigate} onOpenSource={onOpenSource} onRefresh={()=>void generate({period:selected.period,refresh:true})}/>}</>}
 </div>;
}

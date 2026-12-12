import {useCallback,useEffect,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,type Project,type Citation,type ReportRef} from "./types";
import {ContextPage} from "./context";
import {MemoryPage} from "./memory-page";
import {WorkPage} from "./work-page";
import {PeoplePage} from "./people-page";
import {ChatPage} from "./chat-page";
import {InboxPage} from "./inbox-page";
import {ReportsPage} from "./reports-page";
import {ZaloGroupsPage} from "./zalo-groups";
import {ActivityPage} from "./activity-page";
import {ProjectsPage} from "./projects-page";
import {ProfilePage} from "./profile-page";
import {DayPage} from "./day-page";
import {ConversationsPage} from "./conversations-page";
const tabs=[{id:'day',label:'Hôm nay'},{id:'projects',label:'Dự án'},{id:'inbox',label:'Cần duyệt'},{id:'chat',label:'AI Chat'},{id:'context',label:'Tài liệu'},{id:'memory',label:'Tri thức'},{id:'work',label:'Công việc'},{id:'conversations',label:'Hội thoại Zalo'},{id:'people',label:'Con người'},{id:'channels',label:'Nhóm Zalo'},{id:'reports',label:'Báo cáo'},{id:'activity',label:'Hoạt động'},{id:'settings',label:'Thiết lập trợ lý'}];
const read=(key:string)=>{try{return localStorage.getItem(key)||'';}catch{return '';}};
export function CnbPage(){
 const [evidence,setEvidence]=useState<Citation|null>(null);const [chatDraft,setChatDraft]=useState('');
 const [report,setReport]=useState<ReportRef|null>(null);
 const [projects,setProjects]=useState<Project[]>([]);const [projectId,setProjectId]=useState(()=>read('cnb-active-project'));const [tab,setTab]=useState('day');const [error,setError]=useState('');const [loading,setLoading]=useState(true);
 const load=useCallback(async()=>{setError('');try{const result=await api.get<{projects:Project[]}>(`${BASE}/projects`);setProjects(result.projects);const active=result.projects.filter(p=>p.status==='active');setProjectId(old=>active.some(p=>p.id===old)?old:active.length===1?active[0]!.id:'');}catch(err){setError(messageOf(err));}finally{setLoading(false);}},[]);
 useEffect(()=>{void load();},[load]);useEffect(()=>{try{if(projectId)localStorage.setItem('cnb-active-project',projectId);else localStorage.removeItem('cnb-active-project');}catch{}},[projectId]);
 const active=projects.find(p=>p.id===projectId&&p.status==='active');const go=(next:string,project?:string)=>{setReport(null);if(project){setProjectId(project);setEvidence(null);setChatDraft('');}setTab(next);};const openEvidence=(citation:Citation)=>{setEvidence(citation);setTab('context');};const openReport=(ref:ReportRef)=>{setProjectId(ref.project_id);setReport(ref);setTab('reports');};const askDocument=(question:string)=>{setChatDraft(question);setTab('chat');};const needsProject=['inbox','chat','context','memory','work','activity','conversations'].includes(tab);
 return <div className="cnb-page cnb-workspace space-y-4"><header className="cnb-header"><div><p className="cnb-eyebrow">KHÔNG GIAN LÀM VIỆC RIÊNG</p><h1>CNB Assistant</h1><p className="cnb-muted">{new Date().toLocaleDateString('vi-VN',{weekday:'long',day:'numeric',month:'long',year:'numeric'})} · Giờ Việt Nam</p></div><div className="cnb-actions"><a className="cnb-link-button" href="#/p/cnb_assistant/questions">Hỏi &amp; theo dõi</a><a className="cnb-link-button" href="#/p/cnb_assistant/publications">Gửi lên nhóm</a><a className="cnb-link-button" href="#/p/cnb_assistant/zalo">Tài khoản Zalo</a><ui.Button variant="secondary" onClick={()=>void load()}>Làm mới workspace</ui.Button></div></header>
 {error&&<div role="alert"><ui.Notice tone="danger">{error}</ui.Notice></div>}
 {['settings','people'].includes(tab)?<div className="cnb-scope"><strong>Thiết lập toàn workspace</strong><span className="cnb-muted">Một chủ duy nhất · dùng chung cho mọi dự án và nhóm đã cho phép.</span></div>:<div className="cnb-scope"><label htmlFor="cnb-scope">Dự án đang làm việc</label><select id="cnb-scope" value={active?.id||''} onChange={e=>{setProjectId(e.target.value);setEvidence(null);setChatDraft('');}}><option value="">Tất cả dự án · chỉ xem tổng hợp</option>{projects.filter(p=>p.status==='active').map(p=><option key={p.id} value={p.id}>{p.title}</option>)}</select><span className="cnb-muted">{active?`Đang làm việc trong ${active.title}`:'Chọn dự án trước khi nhập hoặc sửa dữ liệu'} · Dữ liệu riêng; chia sẻ theo quyền từng nhóm.</span></div>}
 <nav className="cnb-tabs" aria-label="Chức năng CNB">{tabs.map(t=><button key={t.id} type="button" aria-current={tab===t.id?'page':undefined} onClick={()=>go(t.id)}>{t.label}</button>)}</nav>
 {loading?<p role="status">Đang tải workspace…</p>:<>
 {tab==='day'&&<DayPage projectId={active?.id||''} onNavigate={go}/>}
 {tab==='projects'&&<ProjectsPage projects={projects} onChanged={load} onChoose={id=>go('day',id)}/>}
 {tab==='settings'&&<ProfilePage/>}{tab==='people'&&<PeoplePage/>}{tab==='channels'&&<ZaloGroupsPage initialProject={active?.id}/>}
 {needsProject&&!active&&<ui.Card title="Chọn dự án để tiếp tục"><p>Chọn dự án ở thanh phía trên. Mọi tài liệu, chat và công việc sẽ được lưu đúng dự án này.</p><ui.Button onClick={()=>go('projects')}>Tạo hoặc chọn dự án</ui.Button></ui.Card>}
 {active&&tab==='context'&&<ContextPage key={active.id} project={active} onChanged={load} initialEvidence={evidence} onAsk={askDocument}/>}
 {active&&tab==='inbox'&&<InboxPage key={active.id} project={active} onChanged={load} onOpenSource={openEvidence}/>}
 {active&&tab==='chat'&&<ChatPage key={active.id} project={active} initialMessage={chatDraft} onOpenSource={openEvidence} onOpenReport={openReport}/>}
 {active&&tab==='memory'&&<MemoryPage key={active.id} project={active} onChanged={load} onOpenSource={openEvidence}/>}
 {active&&tab==='work'&&<WorkPage key={active.id} project={active} onChanged={load}/>}
 {tab==='reports'&&<ReportsPage key={active?.id||'workspace'} project={active} projects={projects} onNavigate={go} onOpenSource={openEvidence} initialReport={report}/>}
 {active&&tab==='activity'&&<ActivityPage key={active.id} project={active} onChanged={load}/>}
 {active&&tab==='conversations'&&<ConversationsPage key={active.id} project={active}/>}
 </>}
 </div>;
}

import {useCallback,useEffect,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,type Project} from "./types";

interface Account {id:string;label:string;running:boolean}
interface Group {thread_id:string;name:string}
interface Mapping {id:string;project_id:string;channel:string;thread_id:string;title:string;is_group:boolean;listen:boolean;respond:boolean;reply_note:string;revision:number;share_expires_at?:string|null}

function GroupRow({group,mapping,account,projects,initialProject,onChanged}:{group:Group;mapping?:Mapping;account:string;projects:Project[];initialProject?:string;onChanged:()=>Promise<void>}){
  const [project,setProject]=useState(mapping?.project_id||initialProject||"");
  const [mode,setMode]=useState(mapping?.respond?"reply":mapping?.listen?"listen":"off");
  const [note,setNote]=useState(mapping?.reply_note||"");
  const [confirm,setConfirm]=useState(Boolean(mapping?.respond&&mapping.share_expires_at&&new Date(mapping.share_expires_at).getTime()>Date.now()));const [days,setDays]=useState("30");
  const [busy,setBusy]=useState(false);const [error,setError]=useState("");const [notice,setNotice]=useState("");
  const save=async()=>{
    setBusy(true);setError("");setNotice("");
    try{const result=await api.put<{synced:boolean;detail?:string}>(`${BASE}/connector/accounts/${account}/groups/${encodeURIComponent(group.thread_id)}`,{project_id:project,title:group.name||group.thread_id,mode,reply_note:note,revision:mapping?.revision,confirm_sharing:confirm,expires_days:Number(days)});setNotice(result.synced?"Đã lưu và áp dụng trên Zalo.":result.detail||"Đã lưu; cần đồng bộ lại.");await onChanged();}
    catch(err){setError(messageOf(err));}finally{setBusy(false);}
  };
  return <details className="cnb-group-row"><summary><strong>{group.name}</strong><span>{mapping?.respond?"Trả lời khi được @":mapping?.listen?"Chỉ tiếp nhận":"Chưa bật"}</span></summary>
    {error&&<div role="alert"><ui.Notice tone="danger">{error}</ui.Notice></div>}{notice&&<div role="status"><ui.Notice>{notice}</ui.Notice></div>}
    <div className="cnb-group-fields"><ui.Field label="Nhóm thuộc project nào?"><select value={project} disabled={!!mapping} onChange={e=>setProject(e.target.value)}><option value="">Chọn project</option>{projects.map(p=><option value={p.id} key={p.id}>{p.title}{!p.retention_days?" (chưa có thời hạn lưu)":""}</option>)}</select></ui.Field>
    <ui.Field label="Cho phép trợ lý làm gì?"><select value={mode} onChange={e=>{setMode(e.target.value);setConfirm(false);}}><option value="off">Tắt — không tiếp nhận, không trả lời</option><option value="listen">Chỉ tiếp nhận — ghi nhận nội dung vào project</option><option value="reply">Tiếp nhận + trả lời khi được @</option></select></ui.Field></div>
    {mode==="reply"&&<div className="cnb-zalo-form"><ui.Field label="Nội dung công khai cho nhóm này" hint="Mỗi dòng một ý. Trợ lý chỉ chọn và trả lời đúng các dòng bạn duyệt, không đọc memory riêng hoặc project khác."><textarea className="cnb-textarea" rows={5} value={note} maxLength={8000} onChange={e=>{setNote(e.target.value);setConfirm(false);}} placeholder="Ví dụ: Giờ làm việc của nhóm là 8:00–17:30, từ thứ Hai đến thứ Sáu."/></ui.Field><ui.Field label="Cho phép chia sẻ trong bao nhiêu ngày?"><ui.Input type="number" min={1} max={90} value={days} onChange={e=>{setDays(e.target.value);setConfirm(false);}}/></ui.Field><label className="cnb-check"><input type="checkbox" checked={confirm} onChange={e=>setConfirm(e.target.checked)}/>Tôi xác nhận phiên bản nội dung này được phép chia sẻ với mọi thành viên nhóm trong thời hạn đã chọn.</label><p className="cnb-muted">Câu hỏi kiến thức chỉ dùng nội dung đã duyệt. Chủ đã xác minh có thể @ trợ lý: “nhắc mọi người mai 9h họp” để thông báo ngay trong nhóm này, hoặc “lên lịch ngày mai đi họp lúc 9h cho tôi” để lưu việc nội bộ. Lưu lịch nội bộ chưa bật thông báo nhắc tự động. Model cần cấu hình ở menu Model cho câu hỏi kiến thức.</p>{mapping?.share_expires_at&&<small className="cnb-muted">Đã duyệt chia sẻ · hết hạn: {new Date(mapping.share_expires_at).toLocaleString("vi-VN")}</small>}</div>}
    <ui.Button busy={busy} disabled={busy||!project||(mode==="reply"&&(!note.trim()||!confirm||!Number(days)))} onClick={()=>void save()}>Lưu & áp dụng</ui.Button>
  </details>;
}

export function ZaloGroupsPage({initialProject}:{initialProject?:string}){
  const [accounts,setAccounts]=useState<Account[]>([]);const [projects,setProjects]=useState<Project[]>([]);const [mappings,setMappings]=useState<Mapping[]>([]);
  const [account,setAccount]=useState("");const [groups,setGroups]=useState<Group[]>([]);const [hasMore,setHasMore]=useState(false);const [offset,setOffset]=useState(0);const [query,setQuery]=useState("");const [error,setError]=useState("");const [notice,setNotice]=useState("");const [busy,setBusy]=useState(false);
  const [replies,setReplies]=useState<{title:string;status:string;created_at:string}[]>([]);
  const load=useCallback(async()=>{const [a,p,c]=await Promise.all([api.get<{accounts:Account[]}>(`${BASE}/connector/accounts`),api.get<{projects:Project[]}>(`${BASE}/projects`),api.get<{conversations:Mapping[]}>(`${BASE}/conversations`)]);setAccounts(a.accounts);setProjects(p.projects);setMappings(c.conversations);setAccount(old=>old||a.accounts[0]?.id||"");},[]);
  useEffect(()=>{void load().catch(err=>setError(messageOf(err)));},[load]);
  const loadReplies=async()=>{try{setReplies((await api.get<{replies:{title:string;status:string;created_at:string}[]}>(`${BASE}/connector/replies`)).replies);}catch(err){setError(messageOf(err));}};
  const discover=async(more=false)=>{setBusy(true);setError("");try{const start=more?offset+50:0;const result=await api.get<{groups:Group[];has_more:boolean}>(`${BASE}/connector/accounts/${account}/groups?offset=${start}`);setGroups(old=>more?[...old,...result.groups]:result.groups);setOffset(start);setHasMore(result.has_more);}catch(err){setError(messageOf(err));}finally{setBusy(false);}};
  const sync=async()=>{setBusy(true);setError("");try{await api.patch(`${BASE}/connector/accounts/${account}/listen`,{});await load();setNotice("Đã đồng bộ lại các nhóm được phép.");}catch(err){setError(messageOf(err));}finally{setBusy(false);}};
  const mapped=mappings.filter(m=>m.is_group&&m.channel===`zalo-${account}`);
  const all=Array.from(new Map([...groups,...mapped.filter(m=>!groups.some(g=>g.thread_id===m.thread_id)).map(m=>({thread_id:m.thread_id,name:m.title||m.thread_id}))].map(g=>[g.thread_id,g])).values());
  const filtered=all.filter(g=>g.name.toLocaleLowerCase().includes(query.toLocaleLowerCase()));
  return <div className="cnb-page space-y-4"><header className="cnb-header"><div><h1>Nhóm Zalo & trả lời</h1><p className="cnb-muted">1. Chọn tài khoản → 2. Tải nhóm → 3. Bấm vào nhóm để chọn quyền.</p></div><a href="#/p/cnb_assistant/zalo">Tài khoản Zalo</a></header>
    {error&&<div role="alert"><ui.Notice tone="danger">{error}</ui.Notice></div>}{notice&&<ui.Notice>{notice}</ui.Notice>}
    <ui.Card title="Chọn nhóm từ Zalo"><div className="cnb-form-row"><ui.Field label="Tài khoản đã đăng nhập"><select value={account} onChange={e=>{setAccount(e.target.value);setGroups([]);setOffset(0);setHasMore(false);setError("");}}><option value="">Chọn tài khoản</option>{accounts.map(a=><option value={a.id} key={a.id}>{a.label}{a.running?"":" (chưa kết nối)"}</option>)}</select></ui.Field><ui.Button disabled={busy||!account||!accounts.find(a=>a.id===account)?.running} busy={busy} onClick={()=>void discover()}>Tải danh sách nhóm</ui.Button><ui.Button variant="secondary" disabled={busy||!account} onClick={()=>void sync()}>Đồng bộ lại</ui.Button></div><p className="cnb-muted">Chỉ tải tên nhóm để bạn lựa chọn. Việc tải danh sách không bật đọc tin nhắn hoặc tự trả lời.</p><ui.Field label="Tìm tên nhóm"><ui.Input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Gõ tên nhóm cần bật…"/></ui.Field>
      <div className="cnb-sublist">{filtered.map(g=><GroupRow key={`${account}:${g.thread_id}`} group={g} mapping={mapped.find(m=>m.thread_id===g.thread_id)} account={account} projects={projects} initialProject={initialProject} onChanged={load}/>)}</div>
      {all.length===0&&<ui.Empty>Bấm Tải danh sách nhóm, sau đó chọn nhóm cần dùng. Nếu chưa có project, tạo trong CNB Assistant → Dự án.</ui.Empty>}{hasMore&&<ui.Button variant="secondary" disabled={busy} onClick={()=>void discover(true)}>Tải thêm nhóm</ui.Button>}
    </ui.Card><ui.Card title="Lần trả lời gần đây" aside={<ui.Button variant="secondary" onClick={()=>void loadReplies()}>Kiểm tra kết quả</ui.Button>}>{replies.length===0?<ui.Empty>Bấm Kiểm tra kết quả sau khi @ trợ lý trong nhóm đã bật trả lời.</ui.Empty>:replies.map((r,i)=><p key={i}><strong>{r.title}</strong> · {r.status==="provider_sent"?"Đã gửi tới Zalo (chưa xác nhận đã đọc)":r.status==="unknown"?"Chưa rõ kết quả gửi — không tự gửi lại":r.status==="pending"?"Đang chờ xử lý":r.status==="canceled"?"Đã hủy vì quyền/giới hạn thay đổi":"Xử lý lỗi"} · {new Date(r.created_at).toLocaleString("vi-VN")}</p>)}</ui.Card></div>;
}

export function ZaloGroupsRoute(){return <ZaloGroupsPage/>;}

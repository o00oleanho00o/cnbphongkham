import {useCallback,useEffect,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,type Project} from "./types";

interface Account {id:string;label:string;channel:string;strict_admission:boolean;has_credentials:boolean;running:boolean;listen_user_ids:string[];listen_group_ids:string[];warning?:string|null}
interface Conversation {id:string;project_id:string;channel:string;thread_id:string;is_group:boolean;title:string;listen:boolean;revision:number}
interface Qr {state:string;qr_png_base64?:string|null;detail?:string|null}
const validAccount=(id:string)=>/^[a-z0-9][a-z0-9-]{0,57}$/.test(id);

function AccountsPanel() {
  const [accounts,setAccounts]=useState<Account[]>([]);
  const [accountId,setAccountId]=useState("");const [label,setLabel]=useState("");
  const [qr,setQr]=useState<Record<string,Qr>>({});const [error,setError]=useState("");const [loading,setLoading]=useState(true);const [busy,setBusy]=useState("");
  const load=useCallback(async()=>{
    setLoading(true);setError("");
    try{setAccounts((await api.get<{accounts:Account[]}>(`${BASE}/connector/accounts`)).accounts);}
    catch(err){setAccounts([]);setError(messageOf(err));}finally{setLoading(false);}
  },[]);
  useEffect(()=>{void load();},[load]);
  const create=async()=>{
    setBusy("create");setError("");
    try{await api.post(`${BASE}/connector/accounts`,{id:accountId,label:label.trim()});setAccountId("");setLabel("");await load();}
    catch(err){setError(messageOf(err));}finally{setBusy("");}
  };
  const getQr=async(id:string,start:boolean)=>{
    setBusy(id);setError("");setQr(old=>{const next={...old};delete next[id];return next;});
    try{const status=start?await api.post<Qr>(`${BASE}/connector/accounts/${id}/qr`,{}):await api.get<Qr>(`${BASE}/connector/accounts/${id}/qr`);setQr(old=>({...old,[id]:status}));}
    catch(err){setError(messageOf(err));}finally{setBusy("");}
  };
  const sync=async(id:string)=>{
    setBusy(id);setError("");
    try{await api.patch(`${BASE}/connector/accounts/${id}/listen`,{});await load();}
    catch(err){setError(messageOf(err));}finally{setBusy("");}
  };
  return <ui.Card title="Tài khoản Zalo riêng" aside={<ui.Button variant="secondary" disabled={loading||!!busy} onClick={()=>void load()}>Kiểm tra kết nối</ui.Button>}>
    {error&&<div role="alert"><ui.Notice tone="warning">{error}</ui.Notice></div>}
    <ui.Notice>Connector là dịch vụ riêng. Mapping vẫn dùng được khi connector offline. QR chỉ dành cho operator đăng nhập tài khoản đã được cho phép; kết quả live chưa được nghiệm thu.</ui.Notice>
    <form className="cnb-form-row cnb-sublist" onSubmit={e=>{e.preventDefault();void create();}}>
      <ui.Field label="Account ID" hint="a-z, 0-9 và dấu gạch ngang"><ui.Input required value={accountId} onChange={e=>setAccountId(e.target.value)} maxLength={58} placeholder="cnb-test" pattern="[a-z0-9][a-z0-9-]{0,57}"/></ui.Field>
      <ui.Field label="Nhãn tài khoản"><ui.Input required value={label} onChange={e=>setLabel(e.target.value)} maxLength={100}/></ui.Field>
      <ui.Button type="submit" busy={busy==="create"} disabled={!!busy||!validAccount(accountId)||!label.trim()}>Thêm Zalo cá nhân</ui.Button>
    </form>
    {loading?<p role="status">Đang kiểm tra connector…</p>:accounts.length===0?<ui.Empty>Không có tài khoản đang hiển thị.</ui.Empty>:<div className="cnb-list cnb-sublist">{accounts.map(a=><section className="cnb-account" key={a.id}>
      <div className="cnb-row"><div><strong>{a.label} · {a.id}</strong><small>{a.running?"Đang chạy":"Offline"} · {a.has_credentials?"Có credential":"Chưa đăng nhập"} · {a.strict_admission?"Strict admission":"Cần kiểm tra strict admission"}</small><small>Kênh zalo-{a.id} · listen {a.listen_group_ids.length} group / {a.listen_user_ids.length} DM</small>{a.warning&&<small>{a.warning}</small>}</div>
        <div className="cnb-actions">{a.channel==="zalo_personal"&&<ui.Button variant="secondary" disabled={!!busy} onClick={()=>void getQr(a.id,true)}>Bắt đầu QR</ui.Button>}<ui.Button variant="secondary" disabled={!!busy} onClick={()=>void sync(a.id)}>Đồng bộ listen đã duyệt</ui.Button></div></div>
      {qr[a.id]&&<div className="cnb-qr">{qr[a.id]?.qr_png_base64&&<img alt="Mã QR đăng nhập Zalo dành cho operator" src={`data:image/png;base64,${qr[a.id]?.qr_png_base64}`}/>}<span>{qr[a.id]?.state} · {qr[a.id]?.detail||""}</span><ui.Button variant="secondary" disabled={!!busy} onClick={()=>void getQr(a.id,false)}>Cập nhật trạng thái QR</ui.Button><ui.Button variant="ghost" onClick={()=>setQr(old=>{const next={...old};delete next[a.id];return next;})}>Ẩn QR</ui.Button></div>}
    </section>)}</div>}
  </ui.Card>;
}

export function ChannelsPage({project}:{project:Project}) {
  const [conversations,setConversations]=useState<Conversation[]>([]);
  const [account,setAccount]=useState("");const [thread,setThread]=useState("");const [title,setTitle]=useState("");const [isGroup,setIsGroup]=useState(true);
  const [error,setError]=useState("");const [notice,setNotice]=useState("");const [loading,setLoading]=useState(true);const [busy,setBusy]=useState("");
  const load=useCallback(async()=>{
    setLoading(true);
    try{const result=await api.get<{conversations:Conversation[]}>(`${BASE}/conversations`);setConversations(result.conversations.filter(c=>c.project_id===project.id));}
    catch(err){setError(messageOf(err));}finally{setLoading(false);}
  },[project.id]);
  useEffect(()=>{void load();},[load]);
  const map=async()=>{
    setBusy("map");setError("");setNotice("");
    try{await api.post(`${BASE}/conversations`,{project_id:project.id,channel:`zalo-${account}`,thread_id:thread.trim(),is_group:isGroup,title:title.trim(),listen:false});setThread("");setTitle("");await load();setNotice("Đã map với listen tắt. Kiểm tra đúng account/thread trước khi bật.");}
    catch(err){setError(messageOf(err));}finally{setBusy("");}
  };
  const toggle=async(item:Conversation)=>{
    setBusy(item.id);setError("");setNotice("");
    try{await api.patch(`${BASE}/conversations/${item.id}`,{revision:item.revision,title:item.title,listen:!item.listen,respond:false});await load();setNotice(item.listen?"Đã tắt tiếp nhận ở CNB. Đồng bộ listen để dừng thu tại connector.":"CNB đã duyệt listen. Đồng bộ allowlist ở tài khoản phía trên để áp dụng tại connector.");}
    catch(err){setError(messageOf(err));await load();}finally{setBusy("");}
  };
  return <div className="space-y-4"><AccountsPanel/><ui.Card title="Conversation theo project" aside={<ui.Badge tone="warning">Respond tắt</ui.Badge>}>
    {error&&<div role="alert"><ui.Notice tone="danger">{error}</ui.Notice></div>}{notice&&<div role="status"><ui.Notice>{notice}</ui.Notice></div>}
    <p className="cnb-muted">Project: {project.title}. Cần retention policy và project active trước khi bật listen. Allowlist connector được tính từ toàn bộ mapping đã owner duyệt, không lấy UID từ nội dung chat.</p>
    <form className="cnb-form-row" onSubmit={e=>{e.preventDefault();void map();}}>
      <ui.Field label="Account ID của mapping"><ui.Input required value={account} onChange={e=>setAccount(e.target.value)} pattern="[a-z0-9][a-z0-9-]{0,57}" maxLength={58} placeholder="cnb-test"/></ui.Field>
      <ui.Field label="Thread ID"><ui.Input required value={thread} onChange={e=>setThread(e.target.value)} maxLength={100}/></ui.Field>
      <ui.Field label="Tên conversation"><ui.Input value={title} onChange={e=>setTitle(e.target.value)} maxLength={300}/></ui.Field>
      <label className="cnb-check"><input type="checkbox" checked={isGroup} onChange={e=>setIsGroup(e.target.checked)}/> Là group (bỏ chọn nếu DM)</label>
      <ui.Button type="submit" disabled={!!busy||!validAccount(account)||!thread.trim()}>Map, giữ listen tắt</ui.Button>
    </form>
    {loading?<p role="status">Đang tải mapping…</p>:<div className="cnb-list cnb-sublist">{conversations.length===0?<ui.Empty>Project chưa có mapping.</ui.Empty>:conversations.map(c=><div className="cnb-row" key={c.id}><div><strong>{c.title||c.thread_id}</strong><small>{c.channel} · {c.is_group?"Group":"DM"} · {c.thread_id} · v{c.revision} · {c.listen?"Listen đã duyệt":"Listen tắt"}</small></div><ui.Button variant="secondary" disabled={!!busy||(!c.listen&&!project.retention_days)} busy={busy===c.id} onClick={()=>void toggle(c)}>{c.listen?"Tắt listen":"Duyệt listen"}</ui.Button></div>)}</div>}
  </ui.Card></div>;
}

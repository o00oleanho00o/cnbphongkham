import {useCallback,useEffect,useState} from "react";
import {AccountsPanel} from "./zalo-accounts";
import {api,ui} from "./sdk";
import {BASE,messageOf,type Project} from "./types";

interface Conversation {id:string;project_id:string;channel:string;thread_id:string;is_group:boolean;title:string;listen:boolean;revision:number}
const validAccount=(id:string)=>/^[a-z0-9][a-z0-9-]{0,57}$/.test(id);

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

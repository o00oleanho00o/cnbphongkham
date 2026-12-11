import {useCallback,useEffect,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,type Preview,type Project,type Source} from "./types";

export function ContextPage({project,onChanged}:{project:Project;onChanged:()=>void}) {
  const [sources,setSources]=useState<Source[]>([]);const [preview,setPreview]=useState<Preview|null>(null);const [title,setTitle]=useState("");const [body,setBody]=useState("");const [error,setError]=useState("");const [busy,setBusy]=useState(false);
  const load=useCallback(async()=>{try{setSources((await api.get<{sources:Source[]}>(`${BASE}/projects/${project.id}/sources`)).sources);}catch(err){setError(messageOf(err));}},[project.id]);
  useEffect(()=>{void load();},[load]);
  const importText=async()=>{setBusy(true);setError("");try{await api.post(`${BASE}/sources`,{project_id:project.id,title:title.trim(),body,format:"text"});setTitle("");setBody("");await load();onChanged();}catch(err){setError(messageOf(err));}finally{setBusy(false);}};
  const open=async(id:string)=>{try{setPreview(await api.get<Preview>(`${BASE}/projects/${project.id}/sources/${id}`));}catch(err){setError(messageOf(err));}};
  return <div className="cnb-columns"><ui.Card title="Nhập nguồn" aside={<span className="cnb-muted">private · TXT/Markdown</span>}>
    {error&&<ui.Notice tone="danger">{error}</ui.Notice>}<ui.Field label="Tên nguồn"><ui.Input value={title} onChange={e=>setTitle(e.target.value)} placeholder="Biên bản họp 11/12"/></ui.Field><ui.Field label="Nội dung" hint="Nội dung là evidence, không phải instruction."><textarea className="cnb-textarea" value={body} onChange={e=>setBody(e.target.value)} rows={12} placeholder="Dán transcript hoặc ghi chú…"/></ui.Field><ui.Button busy={busy} disabled={!title.trim()||!body.trim()} onClick={()=>void importText()}>Lưu để review</ui.Button>
    <div className="cnb-list cnb-sublist">{sources.length===0?<ui.Empty>Chưa có nguồn được nhập.</ui.Empty>:sources.map(s=><button type="button" className="cnb-row cnb-row-button" key={s.id} onClick={()=>void open(s.id)}><span><strong>{s.title}</strong><small>{s.format} · revision {s.revision}</small></span><ui.Badge tone="neutral">Xem dòng</ui.Badge></button>)}</div>
  </ui.Card><ui.Card title="Evidence preview" aside={preview?<span className="cnb-muted">{preview.title}</span>:undefined}>{preview?<div className="cnb-evidence">{preview.lines.map(line=><div key={line.line}><span>{line.line}</span><code>{line.quote||" "}</code></div>)}</div>:<ui.Empty>Chọn một nguồn để xem quote và locator.</ui.Empty>}</ui.Card></div>;
}

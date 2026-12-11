import {useCallback,useEffect,useRef,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,type Citation,type Fact,type Project,type Source} from "./types";

const statuses:Record<string,string>={proposed:'Chờ xác nhận',confirmed:'Đã xác nhận',rejected:'Đã từ chối',archived:'Đã lưu trữ',superseded:'Đã thay thế'};
const kinds:Record<string,string>={fact:'Thông tin',claim:'Phát biểu',proposal:'Đề xuất',decision:'Quyết định',preference:'Cách làm việc',inference:'Suy luận'};
interface Revision {revision:number;statement:string;status:string;actor:string;reason:string;at:string}
export function MemoryPage({project,onChanged,onOpenSource}:{project:Project;onChanged:()=>void;onOpenSource?:(citation:Citation)=>void}){
 const [facts,setFacts]=useState<Fact[]>([]);const [sources,setSources]=useState<Source[]>([]);
 const [q,setQ]=useState('');const [state,setState]=useState('');const [source,setSource]=useState('');const [page,setPage]=useState(0);const [more,setMore]=useState(false);
 const [selected,setSelected]=useState<string[]>([]);const [reason,setReason]=useState('Đã xem các ý được chọn và đối chiếu bằng chứng trên Web');
 const [error,setError]=useState('');const [notice,setNotice]=useState('');const [busy,setBusy]=useState('');const [loading,setLoading]=useState(false);
 const [editing,setEditing]=useState<Fact|null>(null);const [statement,setStatement]=useState('');const [editReason,setEditReason]=useState('');const [history,setHistory]=useState<Revision[]>([]);const [historyTitle,setHistoryTitle]=useState('');
 const generation=useRef(0);
 const load=useCallback(async()=>{
   const version=++generation.current;setLoading(true);setError('');
   try{const [f,s]=await Promise.all([api.get<{facts:Fact[];has_more:boolean}>(`${BASE}/projects/${project.id}/facts?q=${encodeURIComponent(q)}&state=${state}&source_id=${source}&page=${page}`),api.get<{sources:Source[]}>(`${BASE}/projects/${project.id}/sources`)]);
     if(version===generation.current){setFacts(f.facts);setMore(f.has_more);setSources(s.sources);setSelected([]);}
   }catch(err){if(version===generation.current)setError(messageOf(err));}finally{if(version===generation.current)setLoading(false);}
 },[project.id,q,state,source,page]);
 useEffect(()=>{void load();},[load]);
 const evidence=(f:Fact)=>onOpenSource?.({source_id:f.source_id,title:f.source_title||'Tài liệu gốc',line_start:f.line,line_end:f.line_end||f.line,source_hash:f.source_hash||''});
 const review=async(fact:Fact,status:'confirmed'|'rejected')=>{
   setBusy(fact.id);setError('');setNotice('');
   try{await api.patch(`${BASE}/projects/${project.id}/facts/${fact.id}`,{revision:fact.revision,status,reason:'Chủ workspace đọc ý và bằng chứng trên Web'});await load();onChanged();setNotice(status==='confirmed'?'Đã xác nhận ý được chọn.':'Đã từ chối ý được chọn.');}
   catch(err){setError(messageOf(err));}finally{setBusy('');}
 };
 const batch=async(status:'confirmed'|'rejected')=>{
   setBusy('batch');setError('');setNotice('');
   try{const result=await api.post<{count:number}>(`${BASE}/projects/${project.id}/facts/batch-review`,{items:facts.filter(f=>selected.includes(f.id)).map(f=>({id:f.id,revision:f.revision})),status,reason});await load();onChanged();setNotice(`Đã ${status==='confirmed'?'xác nhận':'từ chối'} ${result.count} ý đã chọn. Không cấp quyền chia sẻ ra nhóm.`);}
   catch(err){setError(messageOf(err));}finally{setBusy('');}
 };
 const correct=async()=>{
   if(!editing)return;setBusy('edit');setError('');
   try{await api.patch(`${BASE}/projects/${project.id}/facts/${editing.id}`,{revision:editing.revision,status:'confirmed',statement:statement.trim(),reason:editReason.trim()});setEditing(null);await load();onChanged();setNotice('Đã lưu bản sửa của chủ workspace. Trợ lý ưu tiên thông tin đã được sửa này.');}
   catch(err){setError(messageOf(err));}finally{setBusy('');}
 };
 const inspect=async(f:Fact)=>{
   setError('');setBusy('history');
   try{const result=await api.get<{revisions:Revision[]}>(`${BASE}/projects/${project.id}/facts/${f.id}/history`);setHistory(result.revisions);setHistoryTitle(f.statement);}
   catch(err){setError(messageOf(err));}finally{setBusy('');}
 };
 const proposed=facts.filter(f=>f.status==='proposed');
 return <div className="space-y-4">
 {error&&<div role="alert"><ui.Notice tone="danger">{error}</ui.Notice></div>}{notice&&<div role="status"><ui.Notice>{notice}</ui.Notice></div>}
 <ui.Card title="Nguồn tham khảo của trợ lý"><p>Tài liệu tải lên đã dùng được trong chat riêng; bạn không cần duyệt hàng trăm dòng transcript. Các ý bên dưới chỉ dành cho thông tin quan trọng cần xác nhận hoặc sửa chính thức.</p>
 {sources.length===0?<ui.Empty>Chưa có tài liệu. Mở Tài liệu để tải TXT/Markdown hoặc dán nội dung.</ui.Empty>:sources.map(s=><div className="cnb-row" key={s.id}><div><strong>{s.title}</strong><small>{s.line_count?.toLocaleString('vi-VN')} dòng · {s.chunk_count} đoạn tìm kiếm · {s.indexed_at?'Sẵn sàng cho chat riêng':'Đang chuẩn bị'}</small></div><ui.Button variant="secondary" onClick={()=>onOpenSource?.({source_id:s.id,title:s.title,line_start:1,line_end:1,source_hash:s.content_hash})}>Đọc bản gốc</ui.Button></div>)}
 <p className="cnb-muted">Nguồn tham khảo, ý đã xác nhận và quyền chia sẻ ra nhóm là ba việc riêng. Tải tài liệu không tự tạo việc, cam kết hoặc quyền owner từ tên người nói.</p></ui.Card>
 <ui.Card title="Ý quan trọng và thông tin đã xác nhận">
 <div className="cnb-review-filters"><ui.Field label="Tìm ý cần nhớ"><ui.Input value={q} onChange={e=>{setQ(e.target.value);setPage(0);}}/></ui.Field><ui.Field label="Trạng thái tri thức"><select value={state} onChange={e=>{setState(e.target.value);setPage(0);}}><option value="">Tất cả trạng thái</option>{Object.entries(statuses).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></ui.Field><ui.Field label="Lọc theo tài liệu"><select value={source} onChange={e=>{setSource(e.target.value);setPage(0);}}><option value="">Tất cả tài liệu</option>{sources.map(s=><option value={s.id} key={s.id}>{s.title}</option>)}</select></ui.Field></div>
 {proposed.length>0&&<div className="cnb-batch-review"><label className="cnb-check"><input type="checkbox" disabled={!!busy||loading} checked={selected.length===proposed.length&&proposed.length>0} onChange={e=>setSelected(e.target.checked?proposed.map(f=>f.id):[])}/>Chọn {proposed.length} ý đang chờ trên trang này</label>{selected.length>0&&<><strong>Đã chọn {selected.length} ý</strong><ui.Field label="Lý do duyệt các ý đã chọn"><ui.Input value={reason} onChange={e=>setReason(e.target.value)} maxLength={2000}/></ui.Field><div className="cnb-actions"><ui.Button disabled={!!busy||!reason.trim()} busy={busy==='batch'} onClick={()=>void batch('confirmed')}>Xác nhận {selected.length} ý đã chọn</ui.Button><ui.Button variant="secondary" disabled={!!busy||!reason.trim()} onClick={()=>void batch('rejected')}>Từ chối {selected.length} ý đã chọn</ui.Button></div><small>Chỉ áp dụng các ý đang chờ bạn chọn trên trang này. Nếu một ý đã bị sửa, toàn bộ lượt duyệt dừng để bạn tải lại.</small></>}</div>}
 <div className="cnb-list cnb-sublist">{loading?<p role="status">Đang tải tri thức…</p>:facts.length===0?<ui.Empty>Không có ý cần duyệt trong bộ lọc. Bạn vẫn có thể hỏi trợ lý từ tài liệu gốc; để ghi nhớ một ý chính, mở Tài liệu và chọn đoạn có bằng chứng.</ui.Empty>:facts.map(f=><article className="cnb-fact" key={f.id}>
 {f.status==='proposed'&&<input type="checkbox" aria-label={`Chọn ý: ${f.statement}`} disabled={!!busy} checked={selected.includes(f.id)} onChange={e=>setSelected(old=>e.target.checked?[...old,f.id]:old.filter(id=>id!==f.id))}/>}
 <div className="cnb-fact-content"><strong>{f.statement}</strong><small>{kinds[f.kind]||f.kind} · {statuses[f.status]||f.status}{f.corrected_by_owner?' · Chủ đã duyệt / sửa':''}</small><blockquote className="cnb-quote">{f.quote}</blockquote><ui.Button variant="ghost" onClick={()=>evidence(f)}>{f.source_title||'Mở nguồn'} · dòng {f.line}–{f.line_end||f.line}</ui.Button>
 <div className="cnb-actions">{f.status==='proposed'&&<><ui.Button disabled={!!busy} busy={busy===f.id} onClick={()=>void review(f,'confirmed')}>Xác nhận ý này</ui.Button><ui.Button variant="secondary" disabled={!!busy} onClick={()=>void review(f,'rejected')}>Từ chối ý này</ui.Button></>}
 <ui.Button variant="secondary" disabled={!!busy} onClick={()=>{setEditing(f);setStatement(f.statement);setEditReason('');}}>Sửa nội dung</ui.Button><ui.Button variant="ghost" disabled={!!busy} onClick={()=>void inspect(f)}>Lịch sử</ui.Button></div></div></article>)}</div>
 <div className="cnb-actions cnb-sublist"><ui.Button variant="secondary" disabled={page===0||loading} onClick={()=>setPage(p=>p-1)}>Trang trước</ui.Button><span>Trang {page+1}</span><ui.Button variant="secondary" disabled={!more||loading} onClick={()=>setPage(p=>p+1)}>Trang sau</ui.Button></div></ui.Card>
 {editing&&<ui.Card title="Sửa và xác nhận thông tin"><blockquote className="cnb-quote">{editing.quote}</blockquote><ui.Field label="Nội dung đã kiểm tra"><textarea className="cnb-textarea" rows={4} value={statement} onChange={e=>setStatement(e.target.value)} maxLength={10000}/></ui.Field><ui.Field label="Lý do sửa"><ui.Input value={editReason} onChange={e=>setEditReason(e.target.value)} maxLength={2000}/></ui.Field><div className="cnb-actions"><ui.Button disabled={!!busy||!statement.trim()||!editReason.trim()} busy={busy==='edit'} onClick={()=>void correct()}>Lưu bản sửa đã xác nhận</ui.Button><ui.Button variant="ghost" onClick={()=>setEditing(null)}>Hủy sửa</ui.Button></div></ui.Card>}
 {historyTitle&&<ui.Card title="Lịch sử thay đổi"><strong>{historyTitle}</strong>{history.length===0?<p>Chưa có bản cũ. Nội dung hiện tại đang hiển thị ở danh sách.</p>:history.map(h=><div className="cnb-history-item" key={h.revision}><strong>Phiên bản {h.revision} · {statuses[h.status]||h.status}</strong><p>{h.statement}</p><small>{h.reason} · {new Date(h.at).toLocaleString('vi-VN')}</small></div>)}<ui.Button variant="ghost" onClick={()=>setHistoryTitle('')}>Đóng lịch sử</ui.Button></ui.Card>}
 </div>;
}

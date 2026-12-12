import {useCallback,useEffect,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,type Citation,type Passage,type Preview,type Project,type Source} from "./types";

export function ContextPage({project,onChanged,initialEvidence,onAsk}:{project:Project;onChanged:()=>void;initialEvidence?:Citation|null;onAsk?:(question:string)=>void}){
 const [focusLine,setFocusLine]=useState(1);
 const [sources,setSources]=useState<Source[]>([]);const [preview,setPreview]=useState<Preview|null>(null);
 const [title,setTitle]=useState('');const [body,setBody]=useState('');const [statement,setStatement]=useState('');
 const [picked,setPicked]=useState<{line:number;line_end:number;quote:string}|null>(null);
 const [kind,setKind]=useState('claim');const [error,setError]=useState('');const [notice,setNotice]=useState('');
 const [busy,setBusy]=useState('');const [page,setPage]=useState(0);const [more,setMore]=useState(false);const [q,setQ]=useState('');
 const [query,setQuery]=useState('');const [passages,setPassages]=useState<Passage[]>([]);const [searched,setSearched]=useState(false);
 const load=useCallback(async()=>{
   const result=await api.get<{sources:Source[];has_more:boolean}>(`${BASE}/projects/${project.id}/sources?page=${page}&q=${encodeURIComponent(q)}`);
   setSources(result.sources);setMore(result.has_more);
 },[project.id,page,q]);
 useEffect(()=>{void load().catch(err=>setError(messageOf(err)));},[load]);
 const open=useCallback(async(id:string,line=1,selection?:Passage)=>{
   setError('');setPicked(null);setStatement('');setFocusLine(line);
   try{setPreview(await api.get<Preview>(`${BASE}/projects/${project.id}/sources/${id}?page=${Math.floor((line-1)/50)}`));
     if(selection)setPicked({line:selection.line_start,line_end:selection.line_end,quote:selection.quote});
   }catch(err){setError(messageOf(err));}
 },[project.id]);
 useEffect(()=>{if(initialEvidence)void open(initialEvidence.source_id,initialEvidence.line_start);},[initialEvidence,open]);
 useEffect(()=>{if(preview)document.getElementById(`cnb-source-line-${focusLine}`)?.scrollIntoView({block:'nearest'});},[preview,focusLine]);
 const save=async()=>{
   setBusy('source');setError('');setNotice('');
   try{const result=await api.post<{id:string;duplicate:boolean}>(`${BASE}/sources`,{project_id:project.id,title:title.trim(),body,format:'text'});
     setTitle('');setBody('');await load();await open(result.id);onChanged();
     setNotice(result.duplicate?'Tài liệu đã có. Đang mở bản gốc đã lưu.':'Đã lưu. Trợ lý có thể tìm và đọc tài liệu này trong chat riêng ngay; bạn không cần duyệt từng dòng.');
   }catch(err){setError(messageOf(err));}finally{setBusy('');}
 };
 const search=async()=>{
   setBusy('search');setError('');
   try{const result=await api.get<{passages:Passage[]}>(`${BASE}/projects/${project.id}/document-search?q=${encodeURIComponent(query)}`);setPassages(result.passages);setSearched(true);}
   catch(err){setError(messageOf(err));}finally{setBusy('');}
 };
 const remove=async(source:Source)=>{
   if(busy||!window.confirm(`Xóa tài liệu “${source.title}” cùng tri thức, công việc và cam kết dẫn trực tiếp từ nguồn này? Nội dung chat và báo cáo phụ thuộc nguồn sẽ không còn dùng được. Không thể thu hồi nội dung đã gửi ra ngoài.`))return;
   setBusy(source.id);setError('');setNotice('');
   try{await api.del(`${BASE}/projects/${project.id}/sources/${source.id}?revision=${source.revision}`);
     if(preview?.id===source.id){setPreview(null);setPicked(null);setStatement('');}
     setPassages(old=>old.filter(p=>p.source_id!==source.id));
     await load();onChanged();setNotice('Đã xóa tài liệu và vô hiệu hóa nội dung phụ thuộc nguồn. Nguồn Web không được tự đọc lại.');
   }catch(err){setError(messageOf(err));}finally{setBusy('');}
 };
 const fact=async(confirm:boolean)=>{
   if(!preview||!picked)return;setBusy('fact');setError('');setNotice('');
   try{const created=await api.post<{id:string;revision:number;duplicate:boolean}>(`${BASE}/projects/${project.id}/facts`,{source_id:preview.id,line:picked.line,line_end:picked.line_end,quote:picked.quote,statement:statement.trim(),kind});
     if(created.duplicate){setNotice('Ý này đã có trong Tri thức. Mở Tri thức để xem hoặc sửa bản hiện tại; nội dung đã được chủ sửa được giữ nguyên.');setPicked(null);return;}
     if(confirm)await api.patch(`${BASE}/projects/${project.id}/facts/${created.id}`,{revision:created.revision,status:'confirmed',reason:'Chủ workspace xem đoạn gốc và xác nhận ý được chọn'});
     setPicked(null);setStatement('');setNotice(confirm?'Đã xác nhận ý cần ghi nhớ. Bản gốc vẫn giữ nguyên và riêng tư.':'Đã lưu ý chờ xác nhận. Có thể chọn và duyệt nhiều ý cùng lúc trong Tri thức.');onChanged();
   }catch(err){setError(messageOf(err));}finally{setBusy('');}
 };
 const upload=async(file:File|undefined)=>{
   if(!file)return;setError('');
   if(!/\.(txt|md)$/i.test(file.name)||file.size>1000000){setError('Chỉ chọn TXT/Markdown dưới 1 MB. PDF/Word/âm thanh chưa được xử lý ở màn này.');return;}
   const content=await file.text();if(content.includes('\u0000')){setError('File không phải văn bản hợp lệ.');return;}
   setTitle(file.name.replace(/\.(txt|md)$/i,''));setBody(content);setNotice('Đã nạp file. Bấm Lưu tài liệu để trợ lý có thể tra cứu riêng trong dự án.');
 };
 const chooseLine=(line:number)=>{
   if(!preview)return;
   const first=picked&&picked.line_end===picked.line?Math.min(picked.line,line):line;
   const last=picked&&picked.line_end===picked.line?Math.max(picked.line,line):line;
   const selected=preview.lines.filter(l=>l.line>=first&&l.line<=last);
   if(!selected.length)return;
   setPicked({line:first,line_end:last,quote:selected.map(l=>l.quote).join('\n')});setStatement('');
 };
 return <div className="space-y-4">
 {error&&<div role="alert"><ui.Notice tone="danger">{error}</ui.Notice></div>}{notice&&<div role="status"><ui.Notice>{notice}</ui.Notice></div>}
 <ui.Notice>Tài liệu tải lên dùng được ngay trong chat riêng. Bản ghi cuộc họp là nguồn tham khảo, chưa mặc định là sự thật đã chốt. Bạn chỉ cần xác nhận những ý quan trọng muốn trợ lý ghi nhớ chính thức.</ui.Notice>
 <div className="cnb-columns"><ui.Card title="Tài liệu của dự án" aside={<ui.Badge tone="neutral">{project.title} · riêng tư</ui.Badge>}>
 <details className="cnb-import" open={sources.length===0||undefined}><summary>Thêm tài liệu mới</summary><ui.Field label="Chọn file TXT hoặc Markdown"><input type="file" accept=".txt,.md,text/plain,text/markdown" onChange={e=>void upload(e.target.files?.[0])}/></ui.Field>
 <ui.Field label="Tên tài liệu"><ui.Input value={title} onChange={e=>setTitle(e.target.value)} maxLength={300}/></ui.Field>
 <ui.Field label="Nội dung tài liệu"><textarea className="cnb-textarea" value={body} onChange={e=>setBody(e.target.value)} rows={6}/></ui.Field>
 <ui.Button busy={busy==='source'} disabled={!!busy||!title.trim()||!body.trim()} onClick={()=>void save()}>Lưu tài liệu</ui.Button></details>
 <ui.Field label="Tìm tên / nội dung tài liệu"><ui.Input value={q} onChange={e=>{setQ(e.target.value);setPage(0);}}/></ui.Field>
 <div className="cnb-list cnb-sublist">{sources.length===0?<ui.Empty>Chưa có tài liệu trong bộ lọc.</ui.Empty>:sources.map(s=><div className="cnb-document-card" key={s.id}>
 <strong>{s.title}</strong><small>{s.line_count?.toLocaleString('vi-VN')} dòng · {s.character_count?.toLocaleString('vi-VN')} ký tự · {s.chunk_count} đoạn để tra cứu</small>
 <span className="cnb-muted">{s.indexed_at?'Sẵn sàng cho chat riêng · không cần duyệt từng dòng':'Đang chuẩn bị tra cứu'}</span>
 <div className="cnb-actions"><ui.Button variant="secondary" disabled={!!busy} onClick={()=>void open(s.id)}>Đọc bản gốc</ui.Button>{onAsk&&<ui.Button variant="secondary" disabled={!!busy} onClick={()=>onAsk(`Tra cứu tài liệu “${s.title}”: các vấn đề và đề xuất chính là gì? Dẫn nguồn và phân biệt đề xuất với quyết định.`)}>Hỏi trợ lý về tài liệu</ui.Button>}<ui.Button variant="ghost" disabled={!!busy} busy={busy===s.id} onClick={()=>void remove(s)}>Xóa tài liệu</ui.Button></div></div>)}</div>
 <div className="cnb-actions"><ui.Button variant="secondary" disabled={page===0} onClick={()=>setPage(p=>p-1)}>Trang trước</ui.Button><ui.Button variant="secondary" disabled={!more} onClick={()=>setPage(p=>p+1)}>Trang sau</ui.Button></div>
 <div className="cnb-divider"/><form onSubmit={e=>{e.preventDefault();void search();}}><ui.Field label="Tìm đoạn theo từ khóa trong tất cả tài liệu"><ui.Input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Ví dụ: đối soát kho, chăm sóc khách hàng"/></ui.Field><ui.Button type="submit" disabled={!!busy||!query.trim()} busy={busy==='search'}>Tìm đoạn có nguồn</ui.Button></form>
 {searched&&passages.length===0&&<ui.Empty>Chưa tìm được đoạn phù hợp. Thử một vài từ khóa ngắn hơn.</ui.Empty>}
 <div className="cnb-list cnb-sublist">{passages.map((p,i)=><button className="cnb-passage" type="button" key={`${p.source_id}:${p.line_start}:${i}`} onClick={()=>void open(p.source_id,p.line_start,p)}><strong>{p.title} · dòng {p.line_start}–{p.line_end}</strong><p>{p.quote.slice(0,360)}{p.quote.length>360?'…':''}</p><small>Mở đoạn gốc →</small></button>)}</div>
 </ui.Card>
 <ui.Card title={preview?`Bản gốc · ${preview.title}`:'Bản gốc và bằng chứng'}>{!preview?<ui.Empty>Chọn Đọc bản gốc hoặc một kết quả tìm kiếm để mở tài liệu.</ui.Empty>:<>
 <p className="cnb-muted">{preview.total_lines.toLocaleString('vi-VN')} dòng. Mốc thời gian và người nói được giữ nguyên; tên người nói chưa xác minh danh tính Zalo.</p>
 <p>Đọc tự do, không cần duyệt. Nếu cần lưu một ý chính: chọn dòng bắt đầu, rồi chọn dòng kết thúc trong trang này.</p>
 <div className="cnb-evidence">{preview.lines.map(l=><button id={`cnb-source-line-${l.line}`} aria-current={l.line===focusLine?'location':undefined} className="cnb-source-line" aria-pressed={Boolean(picked&&l.line>=picked.line&&l.line<=picked.line_end)} type="button" disabled={!l.quote.trim()} key={l.line} onClick={()=>chooseLine(l.line)}><span>{l.line}</span><code>{l.quote||' '}</code><small>Chọn đoạn</small></button>)}</div>
 <div className="cnb-row"><span>Dòng {preview.page*50+1}–{preview.page*50+preview.lines.length} / {preview.total_lines}</span><div className="cnb-actions"><ui.Button variant="secondary" disabled={preview.page===0} onClick={()=>void open(preview.id,(preview.page-1)*50+1)}>Đoạn trước</ui.Button><ui.Button variant="secondary" disabled={!preview.has_more} onClick={()=>void open(preview.id,(preview.page+1)*50+1)}>Đoạn sau</ui.Button></div></div>
 {picked&&<div className="cnb-sublist"><h3>Ghi nhớ một ý chính · dòng {picked.line}–{picked.line_end}</h3><blockquote className="cnb-quote">{picked.quote}</blockquote><ui.Field label="Ý cần ghi nhớ"><textarea className="cnb-textarea" value={statement} onChange={e=>setStatement(e.target.value)} rows={3} placeholder="Viết ngắn gọn một ý, không cần sao chép toàn bộ đoạn…"/></ui.Field>
 <ui.Field label="Loại thông tin"><select value={kind} onChange={e=>setKind(e.target.value)}><option value="claim">Phát biểu chưa kiểm chứng</option><option value="proposal">Đề xuất</option><option value="fact">Thông tin đã kiểm tra</option><option value="decision">Quyết định</option><option value="preference">Sở thích / cách làm việc</option></select></ui.Field>
 <div className="cnb-actions cnb-sublist"><ui.Button disabled={!!busy||!statement.trim()||picked.quote.length>10000} busy={busy==='fact'} onClick={()=>void fact(true)}>Xác nhận ý đã kiểm tra</ui.Button><ui.Button variant="secondary" disabled={!!busy||!statement.trim()||picked.quote.length>10000} onClick={()=>void fact(false)}>Lưu ý chờ xác nhận</ui.Button><ui.Button variant="ghost" onClick={()=>setPicked(null)}>Bỏ chọn đoạn</ui.Button></div>
 <p className="cnb-muted">Đây là bước tùy chọn. Việc xác nhận không cấp quyền chia sẻ ra nhóm và không tự tạo việc hay cam kết.</p></div>}
 </>}</ui.Card></div></div>;
}

import {useCallback,useEffect,useRef,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,taskLabels,type Citation,type Project} from "./types";

interface InboxItem {id:string;reason:string;entity_type:string;entity_id:string;revision:number;state:string;resolution:string;created_at:string}
interface Entity {id:string;type:string;title:string;state:string;revision:number;assignee_name?:string|null;allowed_transitions?:string[]}
interface Evidence {kind:string;id?:string;title:string;text:string;truncated:boolean;sender_name?:string;sender_uid?:string;source_at?:string|null;received_at?:string;source_id?:string;source_hash?:string;line_start?:number;line_end?:number}
interface Detail {item:InboxItem;entity:Entity|null;evidence:Evidence[];history:{revision:number;from_state:string;to_state:string;reason:string;at:string}[];unavailable?:string}
interface Listing {items:InboxItem[];has_more:boolean;page:number}
const reasons:Record<string,string>={request_assessment:'Yêu cầu cần đánh giá',memory_review:'Tri thức cần xác nhận',completion_review:'Công việc báo xong',completion_claim:'Tin báo xong cần đối chiếu'};
const kinds:Record<string,string>={request:'Yêu cầu',fact:'Tri thức',task:'Công việc',event:'Tin nhắn'};
const states:Record<string,string>={open:'Chờ xử lý',resolved:'Đã xử lý',dismissed:'Đã bỏ qua'};
const requestLabels:Record<string,string>={new:'Mới tiếp nhận',assessing:'Đang đánh giá',accepted:'Đã chấp nhận nội bộ',rejected:'Đã từ chối',deferred:'Tạm hoãn',fulfilled:'Đã đáp ứng',closed:'Đã đóng'};
const requestActions:Record<string,string[]>={new:['assessing','rejected','deferred'],assessing:['accepted','rejected','deferred'],accepted:['fulfilled','closed','deferred'],deferred:['assessing','closed'],fulfilled:['closed'],rejected:['closed']};
const actionLabels:Record<string,string>={assessing:'Bắt đầu đánh giá',accepted:'Chấp nhận nội bộ',rejected:'Từ chối',deferred:'Tạm hoãn',fulfilled:'Đánh dấu đã đáp ứng',closed:'Đóng yêu cầu'};
const factLabels:Record<string,string>={proposed:'Chờ xác nhận',confirmed:'Đã xác nhận',rejected:'Đã từ chối',archived:'Đã lưu trữ',superseded:'Đã thay thế'};

export function InboxPage({project,onChanged,onOpenSource}:{project:Project;onChanged:()=>void;onOpenSource?:(citation:Citation)=>void}) {
 const [items,setItems]=useState<InboxItem[]>([]);const [state,setState]=useState('open');const [kind,setKind]=useState('');const [page,setPage]=useState(0);const [more,setMore]=useState(false);
 const [selected,setSelected]=useState('');const [detail,setDetail]=useState<Detail|null>(null);const [reason,setReason]=useState('');const [error,setError]=useState('');const [listError,setListError]=useState('');const [detailError,setDetailError]=useState('');const [notice,setNotice]=useState('');const [busy,setBusy]=useState('');const [loading,setLoading]=useState(true);const [detailLoading,setDetailLoading]=useState(false);
 const listVersion=useRef(0);const detailVersion=useRef(0);const mutating=useRef(false);const heading=useRef<HTMLHeadingElement>(null);
 const date=(value:string)=>new Date(value).toLocaleString('vi-VN',{timeZone:project.timezone||'Asia/Ho_Chi_Minh'});
 const load=useCallback(async()=>{
  const version=++listVersion.current;setLoading(true);setListError('');
  try{const data=await api.get<Listing>(`${BASE}/inbox?project_id=${project.id}&state=${state}&kind=${kind}&page=${page}`);if(version===listVersion.current){setItems(data.items);setMore(data.has_more);}return data.items;}
  catch(err){if(version===listVersion.current)setListError(messageOf(err));return null;}
  finally{if(version===listVersion.current)setLoading(false);}
 },[project.id,state,kind,page]);
 useEffect(()=>{setSelected('');setDetail(null);setDetailError('');setReason('');void load();return()=>{listVersion.current++;detailVersion.current++;};},[load]);
 useEffect(()=>{if(detail)heading.current?.focus();},[detail]);
 const inspect=async(id:string)=>{
  const version=++detailVersion.current;setSelected(id);setDetail(null);setDetailError('');setDetailLoading(true);setReason('');
  try{const result=await api.get<Detail>(`${BASE}/projects/${project.id}/inbox/${id}`);if(version===detailVersion.current)setDetail(result);}
  catch(err){if(version===detailVersion.current)setDetailError(messageOf(err));}
  finally{if(version===detailVersion.current)setDetailLoading(false);}
 };
 const run=async(label:string,action:()=>Promise<unknown>)=>{
  if(mutating.current)return;mutating.current=true;setBusy(label);setError('');setNotice('');
  try{await action();setReason('');setNotice('Đã cập nhật dữ liệu nội bộ. Không gửi tin ra Zalo.');const rows=await load();if(rows){if(selected&&rows.some(row=>row.id===selected))await inspect(selected);else{setSelected('');setDetail(null);}}onChanged();}
  catch(err){const failure=messageOf(err);await load();if(selected)await inspect(selected);setError(failure);}
  finally{mutating.current=false;setBusy('');}
 };
 const entity=detail?.entity;const canReview=detail?.item.state==='open'&&!busy&&!detailLoading;
 const changeEntity=(target:string)=>{
  if(!entity)return;
  const collection=entity.type==='request'?'requests':entity.type==='fact'?'facts':'tasks';
  void run('entity',()=>api.patch(`${BASE}/projects/${project.id}/${collection}/${entity.id}`,{revision:entity.revision,...(entity.type==='fact'?{status:target}:{state:target}),reason:reason.trim()}));
 };
 return <div className="cnb-inbox space-y-4">
 <ui.Card title="Cần duyệt" aside={<div className="cnb-actions"><ui.Button variant="secondary" disabled={!!busy||loading} onClick={()=>void load()}>Tải lại danh sách</ui.Button><ui.Button variant="secondary" disabled={!!busy||loading} busy={busy==='process'} onClick={()=>void run('process',()=>api.post(`${BASE}/ingress/process?project_id=${project.id}`))}>Xử lý tin đang chờ</ui.Button></div>}>
  <p>Chọn một mục để đọc nội dung và bằng chứng trước khi quyết định. Xác nhận tri thức hoặc chấp nhận yêu cầu chỉ áp dụng nội bộ, không chia sẻ ra nhóm.</p>
  {(error||listError)&&<div role="alert"><ui.Notice tone="danger">{error||listError}</ui.Notice></div>}{notice&&<div role="status"><ui.Notice>{notice}</ui.Notice></div>}
  <div className="cnb-form-row"><ui.Field label="Trạng thái mục cần duyệt"><select disabled={!!busy} value={state} onChange={e=>{setState(e.target.value);setPage(0);}}>{Object.entries(states).map(([value,label])=><option value={value} key={value}>{label}</option>)}</select></ui.Field><ui.Field label="Loại mục cần duyệt"><select disabled={!!busy} value={kind} onChange={e=>{setKind(e.target.value);setPage(0);}}><option value="">Tất cả loại</option>{Object.entries(kinds).map(([value,label])=><option value={value} key={value}>{label}</option>)}</select></ui.Field></div>
 </ui.Card>
 <div className="cnb-columns"><ui.Card title="Danh sách cần xem">
  {loading?<p role="status">Đang tải các mục cần duyệt…</p>:listError?<p>Chưa tải được danh sách mới. Bấm Tải lại danh sách để thử lại.</p>:items.length===0?<ui.Empty>Không có mục trong bộ lọc này. Bạn có thể xem Đã xử lý hoặc Đã bỏ qua để kiểm tra lịch sử.</ui.Empty>:<div className="cnb-list">{items.map(item=><button type="button" className="cnb-row cnb-row-button" aria-pressed={selected===item.id} disabled={!!busy} key={item.id} onClick={()=>void inspect(item.id)}><div><strong>{reasons[item.reason]||'Mục cần kiểm tra'}</strong><small>{kinds[item.entity_type]||'Dữ liệu'} · {states[item.state]} · {date(item.created_at)}</small><span className="cnb-muted">{selected===item.id?'Đang xem nội dung và nguồn':'Mở nội dung và nguồn →'}</span></div></button>)}</div>}
  <div className="cnb-actions cnb-sublist"><ui.Button variant="secondary" disabled={!!busy||loading||page===0} onClick={()=>setPage(p=>p-1)}>Trang trước</ui.Button><span>Trang {page+1}</span><ui.Button variant="secondary" disabled={!!busy||loading||!more} onClick={()=>setPage(p=>p+1)}>Trang sau</ui.Button></div>
 </ui.Card><ui.Card title="Nội dung và bằng chứng">
  {!selected?<p>Chọn một mục trong danh sách để xem bản gốc và thao tác phù hợp.</p>:detailLoading?<p role="status">Đang đọc nội dung và nguồn…</p>:detailError?<><div role="alert"><ui.Notice tone="danger">{detailError}</ui.Notice></div><ui.Button variant="secondary" onClick={()=>void inspect(selected)}>Thử tải lại nội dung</ui.Button></>:detail&&<>
   <h3 ref={heading} tabIndex={-1}>{entity?.title||'Nguồn không còn khả dụng'}</h3>
   {entity&&<p>{kinds[entity.type]} · {entity.type==='task'?taskLabels[entity.state]:entity.type==='request'?requestLabels[entity.state]:entity.type==='fact'?factLabels[entity.state]:'Phát biểu chưa xác minh'}{entity.assignee_name?` · ${entity.assignee_name}`:''}</p>}
   {detail.unavailable&&<ui.Notice tone="warning">{detail.unavailable}</ui.Notice>}
   {entity?.type==='event'&&<ui.Notice>Đây là lời báo từ tin nhắn, chưa xác định công việc nào đã hoàn thành. Chỉ chủ kiểm tra và xác nhận tại Công việc mới đổi trạng thái công việc.</ui.Notice>}
   {detail.evidence.map((source,index)=><section className="cnb-history-item" key={`${source.kind}:${source.id||source.source_id}:${index}`}><strong>{source.title}</strong>{source.kind==='event'?<><p className="cnb-muted">Tên hiển thị: {source.sender_name||'Chưa có tên'} · UID {source.sender_uid}. Tên hiển thị không xác minh danh tính.</p><p className="cnb-muted">{source.source_at?`Gửi lúc ${date(source.source_at)} · `:''}Tiếp nhận {source.received_at?date(source.received_at):'chưa rõ'} · {project.timezone||'Asia/Ho_Chi_Minh'}</p></>:<p className="cnb-muted">Dòng {source.line_start}–{source.line_end}</p>}<blockquote className="cnb-quote">{source.text}</blockquote>{source.truncated&&<p className="cnb-muted">Đang hiển thị tối đa4.000ký tự của bằng chứng này.</p>}{source.source_id&&onOpenSource&&<ui.Button variant="secondary" onClick={()=>onOpenSource({source_id:source.source_id!,title:source.title,source_hash:source.source_hash||'',line_start:source.line_start||1,line_end:source.line_end||source.line_start||1})}>Đọc đoạn trong tài liệu gốc</ui.Button>}</section>)}
   {entity&&detail.evidence.length===0&&<p className="cnb-muted">Mục này được tạo nội bộ, không có nguồn Zalo hoặc tài liệu gốc đi kèm.</p>}
   {detail.history.length>0&&<details className="cnb-sublist"><summary>Lịch sử thay đổi công việc</summary>{detail.history.map(change=><p key={change.revision}>{date(change.at)} · {taskLabels[change.from_state]} → {taskLabels[change.to_state]}: {change.reason}</p>)}</details>}
   {detail.item.resolution&&<p>Lý do đã lưu: {detail.item.resolution}</p>}
   {detail.item.state==='open'?<div className="cnb-sublist"><ui.Field label="Lý do cho mục đang xem"><ui.Input value={reason} disabled={!!busy} maxLength={2000} onChange={e=>setReason(e.target.value)} placeholder="Ghi kết quả đối chiếu hoặc lý do quyết định"/></ui.Field><div className="cnb-actions">
    {entity?.type==='request'&&(requestActions[entity.state]||[]).map(target=><ui.Button key={target} disabled={!canReview||!reason.trim()} busy={busy==='entity'} onClick={()=>changeEntity(target)}>{actionLabels[target]}</ui.Button>)}
    {entity?.type==='fact'&&entity.state==='proposed'&&<><ui.Button disabled={!canReview||!reason.trim()} busy={busy==='entity'} onClick={()=>changeEntity('confirmed')}>Xác nhận tri thức này</ui.Button><ui.Button variant="secondary" disabled={!canReview||!reason.trim()} onClick={()=>changeEntity('rejected')}>Từ chối tri thức này</ui.Button></>}
    {entity?.type==='task'&&entity.allowed_transitions?.includes('completed')&&<><ui.Button disabled={!canReview||!reason.trim()} busy={busy==='entity'} onClick={()=>changeEntity('completed')}>Chủ xác nhận công việc đã xong</ui.Button><ui.Button variant="secondary" disabled={!canReview||!reason.trim()} onClick={()=>changeEntity('in_progress')}>Yêu cầu làm tiếp</ui.Button></>}
    <ui.Button variant="secondary" disabled={!canReview||!reason.trim()} busy={busy==='dismiss'} onClick={()=>void run('dismiss',()=>api.patch(`${BASE}/projects/${project.id}/inbox/${detail.item.id}`,{revision:detail.item.revision,state:'dismissed',reason:reason.trim()}))}>Bỏ qua mục này có lý do</ui.Button>
   </div></div>:<p className="cnb-muted">Đây là lịch sử {states[detail.item.state]?.toLowerCase()}; không thay đổi dữ liệu từ bản xem này.</p>}
  </>}
 </ui.Card></div></div>;
}

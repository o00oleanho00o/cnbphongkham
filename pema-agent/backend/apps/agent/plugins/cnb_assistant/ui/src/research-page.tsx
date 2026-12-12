import {useCallback,useEffect,useRef,useState} from 'react';
import {api,ui} from './sdk';
import {BASE,messageOf,type Citation,type Project} from './types';

interface Result {title:string;url:string;snippet:string}
interface Reading {id:string;url:string;final_url:string;title:string;status:string;body:string;cut:boolean;source_id:string|null;source_hash:string|null;line_count:number|null;error_code:string|null;finished_at:string|null}
interface Research {id:string;query:string;mode:string;status:string;error_code:string|null;created_at:string;retain_until:string;fetch_count:number;results:Result[];pages:Reading[];max_pages:number;origin_event_id?:string|null;origin_retain_until?:string|null}
interface Listing {enabled:boolean;items:Research[];has_more:boolean;daily_limit:number}
const key=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
const failures:Record<string,string>={search_unavailable:'Dịch vụ tìm kiếm chưa trả kết quả đọc được. Bạn có thể nhập một liên kết HTTPS cụ thể ở lượt mới.',blocked:'Địa chỉ bị chặn bởi quy tắc truy cập Web công khai.',timeout:'Trang không trả lời trong thời gian cho phép.',network:'Chưa kết nối hoặc đọc được trang.',redirects:'Trang chuyển hướng quá nhiều lần.',not_text:'Chỉ hỗ trợ trang văn bản, chưa đọc file PDF hoặc tệp tải xuống.',empty:'Trang không có văn bản đọc được, có thể cần đăng nhập hoặc JavaScript.',http_status:'Trang trả lỗi HTTP.',scope_changed:'Phạm vi hoặc cấu hình đã thay đổi trong lúc đọc.',interrupted:'Lượt trước bị gián đoạn. Không tự chạy lại; hãy kiểm tra lịch sử trước khi bắt đầu lượt mới.'};
export function ResearchPage({project,onOpenSource,onAsk}:{project:Project;onOpenSource:(source:Citation)=>void;onAsk:(question:string)=>void}){
 const [mode,setMode]=useState('search');const [query,setQuery]=useState('');const [consent,setConsent]=useState(false);const [requestKey,setRequestKey]=useState(key);
 const [listing,setListing]=useState<Listing|null>(null);const [page,setPage]=useState(0);const [selected,setSelected]=useState<Research|null>(null);
 const [error,setError]=useState('');const [listError,setListError]=useState('');const [notice,setNotice]=useState('');const [busy,setBusy]=useState('');const [loading,setLoading]=useState(true);const [opening,setOpening]=useState(false);
 const [draftMode,setDraftMode]=useState('search');const [draftQuery,setDraftQuery]=useState('');const [draftConsent,setDraftConsent]=useState(false);
 const mutating=useRef(false);const listVersion=useRef(0);const detailVersion=useRef(0);const resultHeading=useRef<HTMLHeadingElement>(null);
 const base=`${BASE}/projects/${project.id}/research`;
 const date=(value:string)=>new Date(value).toLocaleString('vi-VN',{timeZone:project.timezone||'Asia/Ho_Chi_Minh'});
 const load=useCallback(async()=>{const version=++listVersion.current;setLoading(true);setListError('');try{const data=await api.get<Listing>(`${base}?page=${page}`);if(version===listVersion.current)setListing(data);}catch(err){if(version===listVersion.current)setListError(messageOf(err));}finally{if(version===listVersion.current)setLoading(false);}},[base,page]);
 useEffect(()=>{setOpening(false);setSelected(null);void load();return()=>{listVersion.current++;detailVersion.current++;};},[load]);
 useEffect(()=>{if(selected){resultHeading.current?.focus();resultHeading.current?.scrollIntoView({block:'start',behavior:'smooth'});}},[selected?.id]);
 useEffect(()=>{setDraftConsent(false);setDraftMode(selected?.mode||'search');setDraftQuery(selected?.query||'');},[selected?.id]);
 const open=async(id:string)=>{const version=++detailVersion.current;setSelected(null);setOpening(true);setError('');setNotice('');try{const data=await api.get<Research>(`${base}/${id}`);if(version===detailVersion.current)setSelected(data);}catch(err){if(version===detailVersion.current)setError(messageOf(err));}finally{if(version===detailVersion.current)setOpening(false);}};
 const perform=async(label:string,action:()=>Promise<void>)=>{if(mutating.current)return;mutating.current=true;detailVersion.current++;setOpening(false);setBusy(label);setError('');setNotice('');try{await action();await load();}catch(err){setError(messageOf(err));await load();}finally{mutating.current=false;setBusy('');}};
 const start=()=>{const confirmed=consent;const input=query.trim();setConsent(false);void perform('start',async()=>{const result=await api.post<Research>(base,{mode,query:input,confirm_public:confirmed,request_key:requestKey});setSelected(result);setRequestKey(key());});};
 const read=(url:string)=>{if(!selected)return;void perform(url,async()=>{setSelected(await api.post<Research>(`${base}/${selected.id}/read`,{url,confirm_public:true}));});};
 const confirmDraft=()=>{if(!selected)return;const confirmed=draftConsent;setDraftConsent(false);void perform('confirm',async()=>{setSelected(await api.post<Research>(`${base}/${selected.id}/confirm`,{mode:draftMode,query:draftQuery.trim(),confirm_public:confirmed}));});};
 const save=(reading:Reading)=>{if(!selected)return;void perform(reading.id,async()=>{await api.post(`${base}/${selected.id}/pages/${reading.id}/save`);setSelected(await api.get<Research>(`${base}/${selected.id}`));setNotice('Đã lưu tài liệu riêng độc lập. Chỉ chủ đọc trong Tài liệu hoặc AI Chat; nguồn Web chưa được xác minh.');});};
 const remove=()=>{if(!selected||!window.confirm('Xóa lịch sử và bản đọc tạm của lượt này? Tài liệu độc lập đã lưu vẫn còn; xóa các tài liệu đó tại Tài liệu.'))return;void perform('delete',async()=>{await api.del(`${base}/${selected.id}`);setSelected(null);setNotice('Đã xóa lịch sử lượt tra cứu.');});};
 return <div className="cnb-research space-y-4">
 <ui.Card title="Nghiên cứu Web công khai">
  <p>Nhập nguyên câu tìm kiếm công khai hoặc liên kết HTTPS. Câu tìm kiếm được gửi tới DuckDuckGo; trang bạn chọn đọc được truy cập từ server. Kiểm tra nội dung trước khi xác nhận.</p>
  <p className="cnb-muted">Mỗi lượt tối đa 5 kết quả và 3 lần đọc trang, kể cả lần lỗi; tối đa 20 lượt trong 24 giờ. Chưa đọc trang cần đăng nhập, PDF hoặc trang chỉ có JavaScript. Chủ đề riêng dùng AI Chat hoặc Tài liệu.</p>
  {error&&<ui.Notice tone="danger">{error}</ui.Notice>}{notice&&<ui.Notice>{notice}</ui.Notice>}
  {listing&&!listing.enabled&&<ui.Notice tone="warning">Nghiên cứu Web đang tắt trên server.</ui.Notice>}
  <ui.Field label="Cách tra cứu"><select value={mode} disabled={!!busy} onChange={e=>{setMode(e.target.value);setConsent(false);setRequestKey(key());setQuery('');}}><option value="search">Tìm kiếm công khai</option><option value="url">Đọc một liên kết HTTPS</option></select></ui.Field>
  <ui.Field label={mode==='search'?'Nguyên câu tìm kiếm công khai':'Liên kết HTTPS công khai'} hint={mode==='search'?'Chỉ câu này được gửi tới DuckDuckGo; server không ghép hồ sơ, tên dự án, lịch sử hoặc tài liệu riêng.':'Nhập địa chỉ không kèm tài khoản/mật khẩu. Server kiểm địa chỉ công khai ở từng bước chuyển hướng.'}><textarea className="cnb-textarea" rows={3} disabled={!!busy} value={query} maxLength={mode==='search'?400:2000} onChange={e=>{setQuery(e.target.value);setConsent(false);setRequestKey(key());}} placeholder={mode==='search'?'Ví dụ: so sánh các phương pháp quản lý dự án Kanban và Scrum':'https://…'}/></ui.Field>
  <label className="cnb-digest-consent"><input type="checkbox" checked={consent} disabled={!!busy} onChange={e=>setConsent(e.target.checked)}/><span>Tôi xác nhận nguyên nội dung trên là công khai, cho phép gửi câu tìm kiếm hoặc truy cập liên kết này và các trang tôi chọn đọc. Xác nhận chỉ cho lượt này.</span></label>
  <ui.Button busy={busy==='start'} disabled={!!busy||opening||!query.trim()||!consent||!listing?.enabled} onClick={start}>{mode==='search'?'Tìm trên Web':'Đọc liên kết công khai'}</ui.Button>
  <p className="cnb-muted">Nếu yêu cầu bị ngắt, tải lại lịch sử để kiểm tra kết quả trước khi gửi lại. Lượt cũ không tự chạy lại.</p>
 </ui.Card>
 <div className="cnb-columns"><ui.Card title="Lịch sử nghiên cứu" aside={<ui.Button variant="secondary" disabled={!!busy||loading} onClick={()=>void load()}>Tải lại lịch sử</ui.Button>}>
  {listError&&<ui.Notice tone="danger">{listError}</ui.Notice>}{loading?<p role="status">Đang tải lịch sử…</p>:!listError&&(listing?.items.length?<div className="cnb-list">{listing.items.map(item=><button className="cnb-row cnb-row-button" type="button" disabled={!!busy||opening} key={item.id} onClick={()=>void open(item.id)}><div><strong>{item.query}</strong><small>{date(item.created_at)} · {item.status==='draft'?'Nháp từ chat Zalo riêng · chưa truy cập Web':item.status==='searching'?'Đang tìm':item.status==='failed'?'Chưa hoàn tất':'Có kết quả'} · {item.fetch_count}/3 lần đọc</small></div></button>)}</div>:<ui.Empty>Không có lượt nghiên cứu còn khả dụng trong trang này.</ui.Empty>)}
  <div className="cnb-actions cnb-sublist"><ui.Button variant="secondary" disabled={!!busy||loading||page===0} onClick={()=>{setSelected(null);setPage(n=>n-1);}}>Trang nghiên cứu trước</ui.Button><span>Trang {page+1}</span><ui.Button variant="secondary" disabled={!!busy||loading||!listing?.has_more} onClick={()=>{setSelected(null);setPage(n=>n+1);}}>Trang nghiên cứu sau</ui.Button></div>
 </ui.Card><ui.Card title="Kết quả và nguồn">
  {opening?<p role="status">Đang tải kết quả…</p>:!selected?<p>Chọn một lượt nghiên cứu hoặc bắt đầu tìm kiếm ở trên.</p>:<>
   <h3 ref={resultHeading} tabIndex={-1}>{selected.query}</h3><p className="cnb-muted">{date(selected.created_at)} · Bản đọc tạm giữ tới {date(selected.retain_until)} · {selected.fetch_count}/{selected.max_pages} lần đọc.</p>
   {selected.origin_event_id&&<ui.Notice>Lượt này bắt nguồn từ chat Zalo riêng. Nguồn và quyền chat phải còn hiệu lực để mở hoặc tiếp tục. Hạn lưu tin gốc: {selected.origin_retain_until?date(selected.origin_retain_until):'không còn khả dụng'}. Tài liệu Web được chủ lưu độc lập có cách xóa riêng.</ui.Notice>}
   {selected.status==='draft'&&<section className="cnb-sublist" aria-label="Kiểm tra nháp nghiên cứu từ Zalo">
    <h4>Kiểm tra câu tìm trước khi gửi ra Web</h4><p>Tin riêng chỉ tạo nháp, chưa truy cập mạng. Kiểm tra và loại bỏ nội dung riêng khỏi câu tìm trước khi xác nhận. Chỉ nguyên nội dung bạn duyệt dưới đây được gửi ra ngoài.</p>
    <ui.Field label="Cách tra cứu của nháp"><select disabled={!!busy} value={draftMode} onChange={e=>{setDraftMode(e.target.value);setDraftConsent(false);}}><option value="search">Tìm kiếm công khai</option><option value="url">Đọc một liên kết HTTPS</option></select></ui.Field>
    <ui.Field label="Nội dung công khai của nháp"><textarea className="cnb-textarea" disabled={!!busy} rows={4} maxLength={draftMode==='search'?400:2000} value={draftQuery} onChange={e=>{setDraftQuery(e.target.value);setDraftConsent(false);}}/></ui.Field>
    <p className="cnb-muted">{draftQuery.length}/{draftMode==='search'?400:2000} ký tự. {draftMode==='url'?'Chỉ đọc liên kết HTTPS công khai.':'Chỉ câu này được gửi tới DuckDuckGo.'}</p>
    <label className="cnb-digest-consent"><input type="checkbox" disabled={!!busy} checked={draftConsent} onChange={e=>setDraftConsent(e.target.checked)}/><span>Tôi đã kiểm tra nháp này, xác nhận nội dung trên là công khai và cho phép tra cứu câu tìm hoặc liên kết này cùng các trang tôi chọn đọc.</span></label>
    <ui.Button disabled={!!busy||!draftQuery.trim()||draftQuery.length>(draftMode==='search'?400:2000)||!draftConsent} busy={busy==='confirm'} onClick={confirmDraft}>Xác nhận nội dung công khai & tra cứu</ui.Button>
   </section>}
   {selected.error_code&&<ui.Notice tone="warning">{failures[selected.error_code]||'Lượt nghiên cứu chưa hoàn tất.'}</ui.Notice>}
   {selected.status==='searching'&&<p role="status">Lượt đang chạy. Tải lại lịch sử rồi mở lại; nếu gián đoạn quá một phút, hệ thống ghi lỗi và không tự thử lại.</p>}
   <div className="cnb-list">{selected.results.map((result,index)=>{const reading=selected.pages.find(v=>v.url===result.url);return <section className="cnb-history-item" key={`${result.url}:${index}`}><strong>{result.title}</strong><p className="cnb-muted cnb-research-url">{result.url}</p>{result.snippet&&<p>{result.snippet}</p>}
    {!reading?<ui.Button variant="secondary" disabled={!!busy||selected.fetch_count>=selected.max_pages} busy={busy===result.url} onClick={()=>read(result.url)}>Đọc trang công khai này</ui.Button>:<>
     {reading.status==='reading'&&<p role="status">Đang đọc trang. Tải lại lịch sử để kiểm tra kết quả.</p>}
     {reading.error_code&&<ui.Notice tone="warning">{failures[reading.error_code]||'Chưa đọc được trang.'}</ui.Notice>}
     {reading.status==='ready'&&<><p className="cnb-muted">Nguồn cuối: {reading.final_url} · Truy cập {reading.finished_at?date(reading.finished_at):'chưa rõ'}. {reading.cut?'Bản đọc đã cắt ở 12.000 ký tự hoặc giới hạn tải.':'Văn bản đọc được trong giới hạn tải.'}</p><ui.Notice>Nội dung từ Web là nguồn tham khảo chưa kiểm chứng. Kiểm tra ngày, tác giả và phạm vi trước khi dùng làm quyết định.</ui.Notice>
      {reading.body?<><blockquote className="cnb-quote cnb-research-preview">{reading.body}</blockquote><ui.Button disabled={!!busy} busy={busy===reading.id} onClick={()=>save(reading)}>Lưu làm tài liệu riêng độc lập</ui.Button><p className="cnb-muted">Bản lưu là tài liệu riêng độc lập trong dự án, dùng cho AI Chat. Xóa lịch sử nghiên cứu vẫn giữ tài liệu này; bạn xóa tại Tài liệu.</p></>:reading.source_id?<ui.Button variant="secondary" disabled={!!busy} onClick={()=>onOpenSource({source_id:reading.source_id!,source_hash:reading.source_hash||'',title:reading.title||'Nguồn Web',line_start:1,line_end:Math.min(35,reading.line_count||1)})}>Mở tài liệu đã lưu</ui.Button>:<p>Nguồn đã xóa hoặc không còn khả dụng. Không tự đọc lại trang.</p>}
     </>}
    </>}
   </section>;})}</div>
   {selected.pages.some(p=>p.source_id)&&<ui.Button disabled={!!busy} onClick={()=>onAsk(`Phân tích chủ đề “${selected.query}” dựa trên các tài liệu Web đã lưu trong dự án: ${selected.pages.filter(p=>p.source_id).map(p=>p.title||p.final_url).join('; ')}. Phân biệt thông tin nguồn chưa kiểm chứng, điều chưa chắc và đề xuất; dẫn nguồn và ngày truy cập.`)}>Thảo luận từ tài liệu đã lưu</ui.Button>}
   <div className="cnb-sublist"><ui.Button variant="secondary" disabled={!!busy} onClick={remove}>Xóa lịch sử lượt này</ui.Button></div>
  </>}
 </ui.Card></div>
 </div>;
}

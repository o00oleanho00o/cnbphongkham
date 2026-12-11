import {useCallback,useEffect,useRef,useState} from 'react';
import {api,ui} from './sdk';
import {BASE,messageOf} from './types';

interface Target {id:string;title:string;channel:string;thread_id:string;project_title:string}
interface Recipient {id:string;name:string;account:string;external_id:string;last_seen_at:string|null}
interface Item {id:string;revision:number;status:string;publication_id:string;publication_status:string;publication_revision:number;public_text:string;group_title:string;channel:string;thread_id:string;project_title:string;recipient_name:string|null;recipient_uid:string|null;code:string;deadline:string;finished_at:string|null;engine_id:number|null}
interface List {items:Item[];has_more:boolean;configured:boolean;engine:{enabled:boolean;attached:boolean};runtime:{last_tick_at:string;last_error_code:string|null}|null}
interface Review {id:string;revision:number;review_digest:string;preview:{title:string;channel:string;thread_id:string;project_title:string;public_text:string;valid_until:string}}
interface Result {question_id:string;status:'claim';evidence:{id:string;sender_id:string;source_at:string|null;received_at:string;body:string;truncated:boolean}}
const nonce=()=>Array.from(crypto.getRandomValues(new Uint8Array(12)),v=>v.toString(16).padStart(2,'0')).join('');
const when=(v:string)=>new Date(v).toLocaleString('vi-VN');
const statusLabels:Record<string,string>={pending:'Chờ duyệt câu hỏi',waiting:'Đang chờ đúng người trả lời',closing:'Hết thời gian chờ · đang kiểm tra tin đã nhận',answered:'Đã nhận phản hồi có nguồn',canceled:'Đã dừng theo dõi',expired:'Đã hết thời gian chờ',unavailable:'Đã dừng · nguồn hoặc quyền đã đổi',unknown:'Chưa rõ kết quả gửi · không tự gửi lại'};
function label(item:Item){
 if(item.status==='pending'&&item.publication_status==='queued')return 'Đã duyệt · đang chờ gửi';
 if(item.status==='pending'&&item.publication_status==='sending')return 'Đang gửi câu hỏi';
 if(item.status==='pending'&&item.publication_status==='provider_sent')return 'Zalo đã nhận câu hỏi · đang bắt đầu theo dõi';
 return statusLabels[item.status]||item.status;
}

export function QuestionsPage(){
 const [list,setList]=useState<List|null>(null);const [targets,setTargets]=useState<Target[]>([]);
 const [loading,setLoading]=useState(true);const [busy,setBusy]=useState('');const [error,setError]=useState('');const [notice,setNotice]=useState('');
 const [page,setPage]=useState(0);const [target,setTarget]=useState('');const [recipient,setRecipient]=useState('');
 const [recipients,setRecipients]=useState<Recipient[]>([]);const [recipientLoading,setRecipientLoading]=useState(false);
 const [question,setQuestion]=useState('');const [minutes,setMinutes]=useState(1440);const [requestKey,setRequestKey]=useState(nonce);
 const [review,setReview]=useState<Review|null>(null);const [consent,setConsent]=useState(false);const [result,setResult]=useState<Result|null>(null);
 const panel=useRef<HTMLElement>(null);const resultPanel=useRef<HTMLElement>(null);
 const load=useCallback(async()=>{const [rows,groups]=await Promise.all([
  api.get<List>(`${BASE}/group-questions?page=${page}`),api.get<{targets:Target[]}>(`${BASE}/publications/targets`)
 ]);setList(rows);setTargets(groups.targets);},[page]);
 useEffect(()=>{setLoading(true);void load().catch(e=>setError(messageOf(e))).finally(()=>setLoading(false));},[load]);
 useEffect(()=>{const timer=setInterval(()=>void load().catch(e=>setError(messageOf(e))),5000);return()=>clearInterval(timer);},[load]);
 useEffect(()=>{let current=true;setRecipients([]);setRecipient('');if(!target)return;
  setRecipientLoading(true);void api.get<{items:Recipient[]}>(`${BASE}/group-questions/recipients?conversation_id=${encodeURIComponent(target)}`)
   .then(rows=>{if(current)setRecipients(rows.items);}).catch(e=>{if(current)setError(messageOf(e));})
   .finally(()=>{if(current)setRecipientLoading(false);});return()=>{current=false;};
 },[target]);
 useEffect(()=>{if(review){panel.current?.focus({preventScroll:true});panel.current?.scrollIntoView({block:'start'});}},[review]);
 useEffect(()=>{if(result){resultPanel.current?.focus({preventScroll:true});resultPanel.current?.scrollIntoView({block:'start'});}},[result]);
 useEffect(()=>{if(list&&result&&!list.items.some(item=>item.id===result.question_id&&item.status==='answered'))setResult(null);},[list,result]);
 const healthy=!!list?.configured&&list.engine.enabled&&list.engine.attached&&!!list.runtime&&!list.runtime.last_error_code&&Date.now()-new Date(list.runtime.last_tick_at).getTime()<60000;
 const reviewQuestion=list?.items.find(item=>item.publication_id===review?.id);
 const showPreview=async(publicationId:string,revision:number)=>{
  setConsent(false);setReview(null);setReview(await api.post<Review>(`${BASE}/publications/${publicationId}/preview`,{revision}));
 };
 const create=async()=>{setBusy('create');setError('');setNotice('');try{
  const made=await api.post<{id:string;publication_id:string;publication_revision:number}>(`${BASE}/group-questions`,{conversation_id:target,identity_id:recipient,question,wait_minutes:minutes,request_key:requestKey});
  setQuestion('');setRequestKey(nonce());await load();await showPreview(made.publication_id,made.publication_revision);
 }catch(e){setError(messageOf(e));await load().catch(()=>{});}finally{setBusy('');}};
 const preview=async(item:Item)=>{setBusy(item.id);setError('');try{await showPreview(item.publication_id,item.publication_revision);await load();}catch(e){setError(messageOf(e));await load().catch(()=>{});}finally{setBusy('');}};
 const approve=async()=>{if(!review)return;setBusy('approve');setError('');try{
  await api.post(`${BASE}/publications/${review.id}/approve`,{revision:review.revision,review_digest:review.review_digest,confirm_all_members:consent});
  setReview(null);setConsent(false);setNotice('Đã xếp gửi câu hỏi một lần. Trạng thái bên dưới phân biệt gửi và nhận phản hồi; trợ lý không tự hỏi tiếp.');await load();
 }catch(e){setError(messageOf(e));await load().catch(()=>{});}finally{setBusy('');}};
 const cancel=async(item:Item)=>{setBusy(item.id);setError('');try{
  await api.post(`${BASE}/group-questions/${item.id}/cancel`,{revision:item.revision});if(review?.id===item.publication_id){setReview(null);setConsent(false);}
  setNotice('Đã dừng theo dõi và hủy câu hỏi còn chờ gửi. Tin đã gửi lên Zalo vẫn ở trong nhóm.');await load();
 }catch(e){setError(messageOf(e));await load().catch(()=>{});}finally{setBusy('');}};
 const openResult=async(item:Item)=>{setBusy(item.id);setError('');setResult(null);try{setResult(await api.get<Result>(`${BASE}/group-questions/${item.id}/result`));}catch(e){setError(messageOf(e));await load().catch(()=>{});}finally{setBusy('');}};
 const enable=async()=>{setBusy('enable');setError('');try{await api.patch('/v1/admin/settings',{cases_enabled:true});setNotice('Đã bật công tắc chung của bộ theo dõi. Trạng thái hoạt động sẽ cập nhật trong vài giây.');await load();}catch(e){setError(messageOf(e));}finally{setBusy('');}};
 return <div className="cnb-page cnb-workspace space-y-4">
  <header className="cnb-header"><div><p className="cnb-eyebrow">HỎI CÔNG KHAI · KẾT QUẢ RIÊNG CHO CHỦ</p><h1>Hỏi &amp; theo dõi</h1><p className="cnb-muted">Hỏi một người trong nhóm đã cho phép, chờ một phản hồi có mã đối chiếu, rồi xem nguyên văn và nguồn tại đây.</p></div><ui.Button variant="secondary" disabled={!!busy} onClick={()=>void load().catch(e=>setError(messageOf(e)))}>Làm mới trạng thái</ui.Button></header>
  {error&&<div role="alert"><ui.Notice tone="danger">{error}</ui.Notice></div>}{notice&&<div role="status"><ui.Notice>{notice}</ui.Notice></div>}
  {loading&&<p role="status">Đang tải các trao đổi…</p>}
  {list&&!list.configured&&<ui.Notice>Bộ theo dõi chưa được cấu hình trên server.</ui.Notice>}
  {list?.configured&&!list.engine.enabled&&<ui.Card title="Bật bộ theo dõi trước khi tạo câu hỏi"><p>Công tắc này áp dụng chung cho các lượt theo dõi của trợ lý. Mỗi câu hỏi vẫn cần bạn xem đích, nội dung và duyệt gửi riêng.</p><ui.Button busy={busy==='enable'} disabled={!!busy} onClick={()=>void enable()}>Bật bộ theo dõi</ui.Button></ui.Card>}
  {list?.engine.enabled&&!healthy&&<ui.Notice tone="danger">Bộ theo dõi chưa có nhịp hoạt động mới hoặc đang lỗi. Chưa thể duyệt gửi câu hỏi; kiểm tra server rồi làm mới.</ui.Notice>}
  <ui.Card title="1. Chọn người và câu hỏi">
   {targets.length===0&&!loading&&<ui.Notice>Chưa có nhóm đủ điều kiện. Mở <a href="#/p/cnb_assistant/zalo-groups">Nhóm Zalo &amp; trả lời</a> để chọn đúng dự án, bật tiếp nhận + trả lời và đặt thời hạn chia sẻ.</ui.Notice>}
   <form onSubmit={e=>{e.preventDefault();void create();}}>
    <ui.Field label="Nhóm sẽ nhận câu hỏi"><select value={target} disabled={!!busy||!!review} onChange={e=>setTarget(e.target.value)}><option value="">Chọn đúng nhóm và tài khoản</option>{targets.map(t=><option key={t.id} value={t.id}>{t.title} · {t.channel.replace(/^zalo-/,'')} · {t.project_title}</option>)}</select></ui.Field>
    <ui.Field label="Người cần trả lời" hint="Danh tính do bạn xác minh trong Con người, thuộc cùng tài khoản Zalo. Dấu đã gặp chỉ nói rằng trợ lý từng nhận tin của UID trong nhóm, không xác nhận thành viên hiện tại."><select value={recipient} disabled={!!busy||!!review||!target||recipientLoading} onChange={e=>setRecipient(e.target.value)}><option value="">{recipientLoading?'Đang tải UID đã xác minh…':'Chọn người theo đúng UID'}</option>{recipients.map(r=><option key={r.id} value={r.id}>{r.name} · UID {r.external_id}{r.last_seen_at?' · đã gặp trong nhóm':''}</option>)}</select></ui.Field>
    {target&&!recipientLoading&&!recipients.length&&<ui.Notice>Chưa có UID phù hợp. Mở <a href="#/p/cnb_assistant/people">Con người</a>, chọn người và xác minh UID từ tài khoản Zalo này, rồi làm mới trang.</ui.Notice>}
    <ui.Field label="Câu hỏi nguyên văn" hint={`${question.length}/600 ký tự · cả nhóm sẽ thấy câu hỏi này`}><textarea className="cnb-textarea" rows={4} maxLength={600} value={question} disabled={!!busy||!!review} onChange={e=>setQuestion(e.target.value)} placeholder="Ví dụ: Phần việc đang phụ trách đã đến đâu, còn vướng gì?"/></ui.Field>
    <ui.Field label="Thời gian chờ tính từ lúc tạo"><select value={minutes} disabled={!!busy||!!review} onChange={e=>setMinutes(Number(e.target.value))}><option value={15}>15 phút</option><option value={60}>1 giờ</option><option value={240}>4 giờ</option><option value={1440}>1 ngày</option></select></ui.Field>
    <ui.Button type="submit" busy={busy==='create'} disabled={!!busy||!!review||!healthy||!target||!recipient||!question.trim()}>Tạo nháp &amp; kiểm tra câu hỏi</ui.Button>
   </form><p className="cnb-muted">Chưa gửi khi tạo nháp. Tối đa 20 trao đổi đang mở và 2 câu hỏi/người trong 24 giờ. Hiện hỗ trợ một câu hỏi và một phản hồi trong nhóm; trợ lý không tự hỏi tiếp hoặc nhắn riêng người được hỏi.</p>
  </ui.Card>
  {review&&<section ref={panel} tabIndex={-1} aria-label="Duyệt câu hỏi"><ui.Card title="2. Kiểm tra câu hỏi trước khi gửi">
   <dl className="cnb-publication-destination"><div><dt>Nhóm</dt><dd>{review.preview.title}</dd></div><div><dt>Tài khoản trợ lý</dt><dd>{review.preview.channel.replace(/^zalo-/,'')}</dd></div><div><dt>Mã nhóm</dt><dd>{review.preview.thread_id}</dd></div><div><dt>Dự án</dt><dd>{review.preview.project_title}</dd></div></dl>
   {reviewQuestion&&<p><strong>Người cần trả lời: {reviewQuestion.recipient_name} · UID {reviewQuestion.recipient_uid}</strong><br/>Hạn nhận phản hồi: {when(reviewQuestion.deadline)}</p>}
   <p className="cnb-publication-text">{review.preview.public_text}</p><ui.Notice>Cả nhóm đọc được câu hỏi. Chỉ phản hồi của đúng UID, bắt đầu bằng mã đối chiếu và gửi trong thời hạn mới được đưa vào kết quả riêng cho bạn. Xác nhận gửi không chứng minh người đó đã nhận hoặc đọc tin.</ui.Notice>
   <label className="cnb-check cnb-sublist"><input type="checkbox" checked={consent} disabled={!!busy} onChange={e=>setConsent(e.target.checked)}/> Tôi đã kiểm tra đúng người, tài khoản, nhóm và cho phép chia sẻ nguyên câu hỏi này với toàn bộ thành viên nhóm.</label>
   <div className="cnb-actions cnb-sublist"><ui.Button busy={busy==='approve'} disabled={!!busy||!consent||!healthy||new Date(review.preview.valid_until).getTime()<=Date.now()} onClick={()=>void approve()}>Duyệt &amp; gửi câu hỏi một lần</ui.Button><ui.Button variant="secondary" disabled={!!busy} onClick={()=>{setReview(null);setConsent(false);}}>Để bản nháp, chưa gửi</ui.Button></div>
  </ui.Card></section>}
  <ui.Card title="3. Theo dõi và nhận kết quả riêng">
   {!loading&&!list?.items.length&&<ui.Empty>Chưa có trao đổi. Chọn nhóm, người và câu hỏi ở trên để bắt đầu.</ui.Empty>}
   <div className="cnb-list">{list?.items.map(item=><article className="cnb-document-card" key={item.id}>
    <div className="cnb-row"><strong>{item.recipient_name||'Danh tính không còn khả dụng'} · {item.group_title}</strong><ui.Badge tone={item.status==='answered'?'success':'neutral'}>{label(item)}</ui.Badge></div>
    <small>{item.project_title} · tài khoản {item.channel.replace(/^zalo-/,'')} · UID {item.recipient_uid||'đã thu hồi'} · hạn {when(item.deadline)}</small>
    {item.public_text&&<p className="cnb-publication-text">{item.public_text}</p>}
    <div className="cnb-actions">{item.status==='pending'&&item.publication_status==='draft'&&<ui.Button variant="secondary" disabled={!!busy||!healthy} onClick={()=>void preview(item)}>Kiểm tra &amp; duyệt câu hỏi</ui.Button>}
     {item.status==='answered'&&<ui.Button disabled={!!busy} onClick={()=>void openResult(item)}>Đọc phản hồi có nguồn</ui.Button>}
     {['pending','waiting'].includes(item.status)&&<ui.Button variant="secondary" disabled={!!busy} onClick={()=>void cancel(item)}>Dừng theo dõi</ui.Button>}</div>
   </article>)}</div>
   <div className="cnb-actions cnb-sublist"><ui.Button variant="secondary" disabled={!!busy||page===0} onClick={()=>setPage(p=>p-1)}>Trang trước</ui.Button><ui.Button variant="secondary" disabled={!!busy||!list?.has_more} onClick={()=>setPage(p=>p+1)}>Trang sau</ui.Button></div>
  </ui.Card>
  {result&&<section ref={resultPanel} tabIndex={-1} aria-label="Kết quả riêng có nguồn"><ui.Card title="Nguyên văn người trả lời · chưa xác minh">
   <p className="cnb-publication-text">{result.evidence.body}</p>{result.evidence.truncated&&<p>Đang hiển thị 10.000 ký tự đầu; mở hội thoại nhóm để xem tin đầy đủ.</p>}
   <p className="cnb-muted">UID {result.evidence.sender_id} · nhận lúc {when(result.evidence.received_at)}{result.evidence.source_at?` · thời điểm nguồn ${when(result.evidence.source_at)}`:''}</p>
   <ui.Notice>Đây là phát biểu có nguồn của người trả lời. Công việc và tri thức chính thức chỉ thay đổi sau khi bạn kiểm tra và xác nhận.</ui.Notice><ui.Button variant="secondary" onClick={()=>setResult(null)}>Đóng kết quả</ui.Button>
  </ui.Card></section>}
 </div>;
}

import {useCallback,useEffect,useState} from 'react';
import {api,ui} from './sdk';
import {BASE,messageOf} from './types';

interface DMPolicy {
 id:string;account:string;external_id:string;enabled:boolean;effective:boolean;revision:number;
 expires_at:string|null;expires_days:number|null;retention_days:number|null;
 connection:'unknown'|'missing'|'paused'|'needs_login'|'offline'|'connected';listen_synced:boolean|null;
 last_received_at:string|null;reply_status:string|null;last_finished_at:string|null;reply_prepared:boolean|null;
}
interface Diagnostics {configured:boolean;checked_at:string;connector_available:boolean|null;identities:DMPolicy[];has_more:boolean}
const validDays=(n:number|undefined,max:number)=>n===undefined||(Number.isInteger(n)&&n>=1&&n<=max);
const when=(v:string)=>new Date(v).toLocaleString('vi-VN');
const connectionLabels:Record<DMPolicy['connection'],string>={
 unknown:'Chưa kiểm tra được kết nối Zalo',missing:'Không tìm thấy tài khoản trợ lý',paused:'Tài khoản trợ lý đang tạm dừng',
 needs_login:'Tài khoản trợ lý chưa đăng nhập',offline:'Phiên đã lưu nhưng chưa kết nối',connected:'Tài khoản trợ lý đang kết nối',
};
const replyLabels:Record<string,string>={pending:'Đang chờ xử lý',provider_sent:'Zalo đã nhận yêu cầu trả lời',unknown:'Chưa rõ kết quả gửi · không tự gửi lại',canceled:'Phản hồi đã bị chặn hoặc hủy',failed:'Xử lý chưa thành công'};

export function OwnerDMSettings(){
 const [data,setData]=useState<Diagnostics|null>(null);const [loading,setLoading]=useState(true);
 const [error,setError]=useState('');const [notice,setNotice]=useState('');const [busy,setBusy]=useState('');
 const [consents,setConsents]=useState<Record<string,boolean>>({});
 const [expiry,setExpiry]=useState<Record<string,number>>({});const [retention,setRetention]=useState<Record<string,number>>({});
 const load=useCallback(async()=>{
  setLoading(true);setError('');
  try{setData(await api.get<Diagnostics>(`${BASE}/owner-dm/diagnostics`));}
  catch(err){setData(null);setError(messageOf(err));}finally{setLoading(false);}
 },[]);
 useEffect(()=>{void load();},[load]);
 const save=async(row:DMPolicy,enabled:boolean)=>{
  setBusy(row.id);setError('');setNotice('');
  try{
   const result=await api.put<{saved:boolean;synced:boolean}>(`${BASE}/owner-dm/${row.id}`,{enabled,revision:row.revision,confirm_private_access:!!consents[row.id],expires_days:expiry[row.id]??row.expires_days??30,retention_days:retention[row.id]??row.retention_days??30});
   setConsents(p=>({...p,[row.id]:false}));await load();
   setNotice(result.synced?(enabled?'Đã lưu và đồng bộ quyền chat riêng. Kiểm tra các bước bên dưới rồi gửi một tin mới.':'Đã tắt chat riêng. Yêu cầu chưa gửi sẽ bị chặn.'):'Đã lưu quyền trên server nhưng chưa đồng bộ được với Zalo. Kiểm tra tài khoản rồi bấm Đồng bộ quyền đã lưu; không cần gia hạn lại.');
  }catch(err){setError(messageOf(err));}finally{setBusy('');}
 };
 const sync=async(row:DMPolicy)=>{
  setBusy(row.id);setError('');setNotice('');
  try{await api.patch(`${BASE}/connector/accounts/${encodeURIComponent(row.account)}/listen`,{});await load();setNotice('Đã đồng bộ các quyền đang được duyệt. Thời hạn và phiên bản quyền chat riêng giữ nguyên.');}
  catch(err){setError(messageOf(err));}finally{setBusy('');}
 };
 return <ui.Card title="Chat riêng Zalo với bạn" aside={<ui.Button variant="secondary" disabled={loading||!!busy} onClick={()=>void load()}>Kiểm tra chat riêng</ui.Button>}>
  <p>Chọn nick của bạn và xác minh một lần ở <a href="#/p/cnb_assistant/people">Con người</a>, bật quyền riêng bên dưới, rồi nhắn trực tiếp tới nick trợ lý. Trong chat riêng không cần @ và không cần chọn dự án trước.</p>
  <p className="cnb-muted">Thử “Xin chào”, “Dự án [tên dự án] thế nào?”, “So sánh [A] và [B]”, “Nhắc tôi sau 10 phút…” hoặc “Nhắc lên nhóm [tên nhóm]: [nội dung]”. Thông báo nhóm tạo nháp để bạn duyệt ở <a href="#/p/cnb_assistant/publications">Gửi lên nhóm</a>; lên lịch công việc chưa tự đặt lời nhắc.</p>
  {error&&<div role="alert"><ui.Notice tone="danger">{error} Bấm Kiểm tra chat riêng để tải lại; trạng thái cũ không được dùng để xác nhận sẵn sàng.</ui.Notice></div>}
  {notice&&<div role="status"><ui.Notice>{notice}</ui.Notice></div>}
  {loading&&<p role="status">Đang kiểm tra quyền, kết nối và tin mới nhất…</p>}
  {data&&<>
   <p className="cnb-muted">Kiểm tra lúc {when(data.checked_at)}. Gửi tin thử rồi bấm Kiểm tra chat riêng để xem kết quả mới; màn này không tự gửi tin.</p>
   {!data.configured&&<ui.Notice tone="warning">Luồng chat riêng chưa được bật trên server. Cần kiểm tra cấu hình dịch vụ trước khi cấp quyền.</ui.Notice>}
   {data.identities.length===0&&<ui.Notice>Chưa có nick chủ được xác minh. Mở <a href="#/p/cnb_assistant/people">Con người → chọn nick của bạn từ danh bạ hoặc thành viên nhóm</a>, xác nhận đây là tài khoản của bạn rồi quay lại kiểm tra. Liên kết UID không tự bật chat riêng.</ui.Notice>}
   {data.identities.map(row=><section className="cnb-section space-y-3" key={row.id}>
    <p><strong>Tài khoản trợ lý: {row.account}</strong> · UID của bạn: <code>{row.external_id}</code></p>
    <ol className="cnb-dm-steps cnb-sublist">
     <li><strong>Quyền trên Web: </strong>{row.effective?'Đã bật':!row.enabled?'Đang tắt':row.expires_at&&new Date(row.expires_at).getTime()<=Date.now()?'Đã hết hạn':'Chưa đủ điều kiện nhận/trả lời'}{row.enabled&&row.expires_at&&<> · đến {when(row.expires_at)}</>}. {!row.enabled?'Tích đồng ý rồi bấm Bật chat riêng & đồng bộ.':!row.effective?'Kiểm tra hạn quyền và liên kết UID trong Con người.':''}</li>
     <li><strong>Kết nối: </strong>{connectionLabels[row.connection]}. {row.connection!=='connected'&&<a href="#/p/cnb_assistant/zalo">Mở Tài khoản Zalo để kiểm tra/đăng nhập hoặc kết nối lại.</a>}</li>
     <li><strong>Đồng bộ UID: </strong>{row.listen_synced===null?'Chưa kiểm tra được.':row.listen_synced?'Connector có UID này trong phạm vi nhận và trả lời.':'UID chưa có đủ trong phạm vi nhận và trả lời của connector.'} {row.effective&&row.listen_synced===false&&'Bấm Đồng bộ quyền đã lưu bên dưới; không cần gia hạn quyền.'}</li>
     <li><strong>Tin mới trong lần cấp quyền hiện tại: </strong>{row.last_received_at?<>Đã nhận lúc {when(row.last_received_at)}. {replyLabels[row.reply_status||'']||'Chưa có kết quả xử lý'}{row.reply_status==='pending'&&row.reply_prepared?' · đã soạn phản hồi':''}{row.last_finished_at?` lúc ${when(row.last_finished_at)}`:''}.</>:<>Chưa có tin được tiếp nhận. Khi quyền, kết nối và đồng bộ đã đủ, gửi “Xin chào” từ nick đúng UID của bạn tới nick trợ lý rồi kiểm tra lại.</>}</li>
    </ol>
    {row.reply_status==='unknown'&&<ui.Notice tone="warning">Kiểm tra hội thoại Zalo trước khi gửi yêu cầu thay thế. Trạng thái chưa rõ không được tự gửi lại.</ui.Notice>}
    <p className="cnb-muted">Quyền đã lưu, kết nối và kết quả trả lời là các bước riêng. Zalo nhận yêu cầu gửi chưa chứng minh bạn đã nhận hoặc đọc. Chưa nhận tin không có nghĩa là trợ lý đã đọc lịch sử cũ.</p>
    <div className="cnb-columns">
     <ui.Field label="Thời hạn quyền mỗi lần lưu (ngày)"><ui.Input type="number" min={1} max={90} value={expiry[row.id]??row.expires_days??30} onChange={e=>setExpiry(p=>({...p,[row.id]:Number(e.target.value)}))}/></ui.Field>
     <ui.Field label="Lưu tin và lịch sử trong (ngày)"><ui.Input type="number" min={1} max={365} value={retention[row.id]??row.retention_days??30} onChange={e=>setRetention(p=>({...p,[row.id]:Number(e.target.value)}))}/></ui.Field>
    </div>
    <p className="cnb-muted">Hết thời hạn lưu: tin, câu trả lời, việc và báo cáo được tạo trực tiếp từ tin hết hạn sẽ được xóa. Tạo lại báo cáo trên Web để giữ bản độc lập. Tắt quyền dừng yêu cầu mới; tin đã gửi trên Zalo không tự thu hồi.</p>
    <label className="cnb-check"><input type="checkbox" checked={!!consents[row.id]} disabled={!!busy} onChange={e=>setConsents(p=>({...p,[row.id]:e.target.checked}))}/> Tôi cho phép trợ lý nhận/trả lời chat riêng với đúng UID này và dùng hồ sơ, tri thức riêng của các dự án trong thời hạn trên.</label>
    <div className="cnb-actions">
     <ui.Button disabled={!!busy||loading||!data.configured||!consents[row.id]||!validDays(expiry[row.id],90)||!validDays(retention[row.id],365)} busy={busy===row.id} onClick={()=>void save(row,true)}>{row.enabled?'Gia hạn, lưu & đồng bộ lại':'Bật chat riêng & đồng bộ'}</ui.Button>
     {row.enabled&&<ui.Button variant="secondary" disabled={!!busy||loading} onClick={()=>void save(row,false)}>Tắt chat riêng</ui.Button>}
     {row.revision>0&&<ui.Button variant="secondary" disabled={!!busy||loading} onClick={()=>void sync(row)}>Đồng bộ quyền đã lưu</ui.Button>}
    </div>
    <p className="cnb-muted">Ô đồng ý chỉ dùng cho lần lưu này và được bỏ tick sau khi lưu. Quyền đã bật vẫn giữ theo trạng thái và hạn ở bước 1; muốn dừng, bấm Tắt chat riêng. Gia hạn thay phiên bản quyền và chặn các lời nhắc/báo riêng đang chờ theo quyền cũ.</p>
   </section>)}
   {data.has_more&&<ui.Notice>Chỉ hiển thị 200 nick chủ đầu tiên. Kiểm tra thêm danh tính ở Con người.</ui.Notice>}
  </>}
 </ui.Card>;
}

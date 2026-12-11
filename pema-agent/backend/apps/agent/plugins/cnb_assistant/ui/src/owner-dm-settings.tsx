import {useEffect,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf} from "./types";

interface DMPolicy {id:string;account:string;external_id:string;enabled:boolean;effective:boolean;revision:number;expires_at:string|null;expires_days:number|null;retention_days:number|null}
const validDays=(n:number|undefined,max:number)=>n===undefined||(Number.isInteger(n)&&n>=1&&n<=max);

export function OwnerDMSettings(){
 const [rows,setRows]=useState<DMPolicy[]|null>(null);const [error,setError]=useState('');const [notice,setNotice]=useState('');
 const [busy,setBusy]=useState('');const [consents,setConsents]=useState<Record<string,boolean>>({});
 const [expiry,setExpiry]=useState<Record<string,number>>({});const [retention,setRetention]=useState<Record<string,number>>({});
 const load=async()=>setRows((await api.get<{identities:DMPolicy[]}>(`${BASE}/owner-dm`)).identities);
 useEffect(()=>{void load().catch(err=>setError(messageOf(err)));},[]);
 const save=async(row:DMPolicy,enabled:boolean)=>{setBusy(row.id);setError('');setNotice('');try{
  const result=await api.put<{saved:boolean;synced:boolean}>(`${BASE}/owner-dm/${row.id}`,{enabled,revision:row.revision,confirm_private_access:!!consents[row.id],expires_days:expiry[row.id]??row.expires_days??30,retention_days:retention[row.id]??row.retention_days??30});
  await load();setConsents(p=>({...p,[row.id]:false}));
  setNotice(result.synced?(enabled?'Đã lưu và đồng bộ chat riêng. Bạn có thể nhắn trực tiếp với tài khoản trợ lý trên Zalo.':'Đã tắt chat riêng. Yêu cầu chưa gửi sẽ bị chặn.'):'Đã lưu quyền trên server nhưng chưa đồng bộ được với Zalo. Kiểm tra tài khoản kết nối rồi lưu & đồng bộ lại.');
 }catch(err){setError(messageOf(err));}finally{setBusy('');}};
 return <ui.Card title="Chat riêng Zalo với bạn">
  <p>Chỉ nick chủ đã xác minh được bật ở đây. Khi bật, trợ lý có thể đọc tin bạn gửi riêng, dùng hồ sơ của bạn và tra cứu tài liệu/công việc của các dự án trong workspace để trả lời đúng chat riêng này.</p>
  <p className="cnb-muted">Yêu cầu “Nhắc lên nhóm [tên nhóm]: [nội dung]” tạo bản nháp; mở <a href="#/p/cnb_assistant/publications">Gửi lên nhóm</a> để kiểm tra đích/nội dung và duyệt một lần. “Lên lịch…” lưu việc nội bộ ở Cá nhân · chủ workspace. Để được nhắc đúng giờ, dùng Lịch & nhắc hẹn hoặc nói “nhắc tôi…” và xem xác nhận đặt nhắc trong tin phản hồi.</p>
  {error&&<div role="alert"><ui.Notice tone="danger">{error}</ui.Notice></div>}
  {notice&&<div role="status"><ui.Notice>{notice}</ui.Notice></div>}
  {rows===null?<p role="status">Đang tải quyền chat riêng…</p>:rows.length===0?<p>Chưa có nick chủ đã xác minh. Chọn nick ở Con người trước.</p>:rows.map(row=><section className="cnb-section space-y-3" key={row.id}>
   <p><strong>Tài khoản trợ lý: {row.account}</strong> · UID của bạn: <code>{row.external_id}</code></p>
   <p><strong>{row.effective?'Quyền nhận và trả lời đã bật':row.enabled?'Quyền đã hết hạn hoặc đang tạm dừng':'Chat riêng đang tắt'}</strong>{row.enabled&&row.expires_at&&<> · hết hạn {new Date(row.expires_at).toLocaleString('vi-VN')}</>}</p>
   <div className="cnb-columns"><ui.Field label="Thời hạn quyền mỗi lần lưu (ngày)"><ui.Input type="number" min={1} max={90} value={expiry[row.id]??row.expires_days??30} onChange={e=>setExpiry(p=>({...p,[row.id]:Number(e.target.value)}))}/></ui.Field>
    <ui.Field label="Lưu tin và lịch sử trong (ngày)"><ui.Input type="number" min={1} max={365} value={retention[row.id]??row.retention_days??30} onChange={e=>setRetention(p=>({...p,[row.id]:Number(e.target.value)}))}/></ui.Field></div>
   <p className="cnb-muted">Hết thời hạn lưu: tin, câu trả lời, việc và báo cáo được tạo trực tiếp từ tin hết hạn sẽ được xóa. Tạo lại báo cáo trên Web để giữ bản độc lập. Tắt quyền sẽ dừng nhận/trả lời mới; lịch sử còn lại theo thời hạn lưu. Tin đã gửi trên Zalo không tự thu hồi.</p>
   <label className="cnb-check"><input type="checkbox" checked={!!consents[row.id]} onChange={e=>setConsents(p=>({...p,[row.id]:e.target.checked}))}/> Tôi cho phép trợ lý nhận/trả lời chat riêng với đúng UID này và dùng hồ sơ, tri thức riêng của các dự án trong thời hạn trên.</label>
   <div className="cnb-actions"><ui.Button disabled={!!busy||!consents[row.id]||!validDays(expiry[row.id],90)||!validDays(retention[row.id],365)} busy={busy===row.id} onClick={()=>void save(row,true)}>{row.enabled?'Gia hạn, lưu & đồng bộ lại':'Bật chat riêng & đồng bộ'}</ui.Button>
    {row.enabled&&<ui.Button variant="secondary" disabled={!!busy} onClick={()=>void save(row,false)}>Tắt chat riêng</ui.Button>}</div>
   <p className="cnb-muted">Ô đồng ý dùng cho lần lưu này; trạng thái quyền đã lưu luôn hiển thị ở phía trên.</p>
  </section>)}
 </ui.Card>;
}

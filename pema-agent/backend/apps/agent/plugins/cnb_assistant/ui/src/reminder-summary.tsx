import {useEffect,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf} from "./types";
interface Item {id:string;title:string;remind_at:string;timezone:string;status:string;route_valid:boolean;acknowledged_at:string|null}
export function ReminderSummary({projectId}:{projectId:string}){
 const [rows,setRows]=useState<Item[]|null>(null);const [error,setError]=useState('');
 useEffect(()=>{void api.get<{reminders:Item[]}>(`${BASE}/reminders?project_id=${encodeURIComponent(projectId)}`).then(r=>setRows(r.reminders.filter(i=>!['canceled','provider_sent'].includes(i.status)&&!i.acknowledged_at).slice(0,6))).catch(err=>setError(messageOf(err)));},[projectId]);
 return <ui.Card title="Nhắc hẹn của bạn" aside={<a className="cnb-link-button" href="#/p/cnb_assistant/reminders">Mở lịch / đặt nhắc</a>}>
 {error?<ui.Notice tone="danger">{error}</ui.Notice>:rows===null?<p role="status">Đang tải nhắc hẹn…</p>:rows.length===0?<ui.Empty>Chưa có nhắc hẹn cần xem. Bạn có thể đặt nhắc cá nhân mà không cần tạo dự án.</ui.Empty>:<div className="cnb-list">{rows.map(r=><a className="cnb-row cnb-row-button" href="#/p/cnb_assistant/reminders" key={r.id}><div><strong>{r.title}</strong><small>{new Date(r.remind_at).toLocaleString('vi-VN',{timeZone:r.timezone})} ({r.timezone})</small></div><span>{r.status==='web_ready'?'Đã đến giờ':r.status==='unknown'?'Kiểm tra kết quả gửi':r.status==='blocked'||!r.route_valid?'Cần kiểm tra quyền':r.status==='expired'?'Đã quá giờ':'Chờ đến giờ'}</span></a>)}</div>}
 </ui.Card>;
}

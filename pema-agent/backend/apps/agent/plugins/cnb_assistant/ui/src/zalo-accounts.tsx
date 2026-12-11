import {useCallback,useEffect,useRef,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf} from "./types";

interface Account {id:string;label:string;channel:string;enabled:boolean;strict_admission:boolean;has_credentials:boolean;running:boolean;listen_user_ids:string[];listen_group_ids:string[];warning?:string|null}
interface Bridge {installed:boolean;running:boolean;error?:string|null}
interface Qr {state:string;qr_png_base64?:string|null;detail?:string|null}
const activeQr=new Set(["idle","starting","waiting_scan","scanned"]);
const qrLabels:Record<string,string>={idle:"Đang chuẩn bị mã QR…",starting:"Đang chuẩn bị mã QR…",waiting_scan:"Mở Zalo trên điện thoại → Quét mã QR.",scanned:"Đã quét mã. Hãy xác nhận đăng nhập trên điện thoại.",success:"Zalo đã xác nhận đăng nhập. Đang kiểm tra kết nối tài khoản…",expired:"Mã QR đã hết hạn. Bấm Đăng nhập bằng QR để tạo mã mới.",error:"Đăng nhập chưa thành công. Bấm Đăng nhập bằng QR để thử lại."};

export function AccountsPanel() {
  const [accounts,setAccounts]=useState<Account[]>([]);
  const [bridge,setBridge]=useState<Bridge|null>(null);
  const [label,setLabel]=useState("");
  const [accepted,setAccepted]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState("");
  const [session,setSession]=useState<{id:string;qr:Qr;started:number}|null>(null);
  const generation=useRef(0);
  const pendingId=useRef("");
  const refresh=useCallback(async()=>{
    const [result,status]=await Promise.all([api.get<{accounts:Account[]}>(`${BASE}/connector/accounts`),api.get<Bridge>(`${BASE}/connector/bridge`)]);
    setAccounts(result.accounts);setBridge(status);
    return result.accounts;
  },[]);
  const load=useCallback(async()=>{
    setLoading(true);setError("");
    try{await refresh();}catch(err){setBridge(null);setError(messageOf(err));}finally{setLoading(false);}
  },[refresh]);
  useEffect(()=>{void load();return()=>{generation.current++;};},[load]);
  // Only one login is observed at a time. Never retry a failed mutation automatically.
  useEffect(()=>{
    if(!session||!activeQr.has(session.qr.state))return;
    let stopped=false;let timer:ReturnType<typeof setTimeout>;
    const version=generation.current;
    const poll=async()=>{
      if(Date.now()-session.started>180000){setSession(old=>old?{...old,qr:{state:"expired"}}:null);return;}
      try{
        const qr=await api.get<Qr>(`${BASE}/connector/accounts/${session.id}/qr`);
        if(stopped||version!==generation.current)return;
        setSession(old=>old?.id===session.id?{...old,qr}:old);
        if(!activeQr.has(qr.state)){await refresh();return;}
        timer=setTimeout(()=>void poll(),2000);
      }catch(err){if(!stopped&&version===generation.current){setError(messageOf(err));setSession(old=>old?{...old,qr:{state:"error"}}:null);}}
    };
    timer=setTimeout(()=>void poll(),2000);
    return()=>{stopped=true;clearTimeout(timer);};
  },[session?.id,session?.started,session?.qr.state,refresh]);
  useEffect(()=>{
    if(session?.qr.state!=="success")return;
    let stopped=false;let timer:ReturnType<typeof setTimeout>;let count=0;
    const check=async()=>{
      try{const rows=await refresh();if(stopped)return;
        if(rows.some(a=>a.id===session.id&&a.has_credentials&&a.running)){setNotice("Đã đăng nhập và kết nối Zalo. Mở Nhóm Zalo & trả lời để chọn nhóm và quyền.");setSession(null);return;}
        if(++count<10)timer=setTimeout(()=>void check(),2000);
        else setNotice("Đã quét QR; tài khoản chưa báo kết nối. Bấm Kiểm tra kết nối để xem trạng thái mới nhất.");
      }catch(err){if(!stopped)setError(messageOf(err));}
    };void check();return()=>{stopped=true;clearTimeout(timer);};
  },[session?.id,session?.qr.state,refresh]);
  const create=async()=>{
    setBusy("create");setError("");setNotice("");
    if(!pendingId.current)pendingId.current=`cnb-${Array.from(crypto.getRandomValues(new Uint8Array(6)),v=>v.toString(16).padStart(2,"0")).join("")}`;
    try{const account=await api.post<Account>(`${BASE}/connector/accounts`,{id:pendingId.current,label:label.trim()});pendingId.current="";setLabel("");setAccepted(false);await refresh();setNotice(`Đã thêm ${account.label}. Bấm Đăng nhập bằng QR ở tài khoản bên dưới.`);}
    catch(err){setError(messageOf(err));await refresh().catch(()=>{});}finally{setBusy("");}
  };
  const start=async(id:string)=>{
    const version=++generation.current;setSession(null);setBusy(id);setError("");setNotice("");
    try{
      // Adding the first account starts the bundled bridge. Wait for it, bounded to 20 seconds.
      let ready=false;
      for(let attempt=0;attempt<10;attempt++){
        const status=await api.get<Bridge>(`${BASE}/connector/bridge`);if(version!==generation.current)return;setBridge(status);
        if(status.running){ready=true;break;}
        if(!status.installed||status.error)break;
        await new Promise(resolve=>setTimeout(resolve,2000));
      }
      if(!ready)throw new Error("Cầu nối Zalo chưa sẵn sàng. Bấm Kiểm tra kết nối rồi thử lại.");
      const qr=await api.post<Qr>(`${BASE}/connector/accounts/${id}/qr`,{});
      if(version===generation.current)setSession({id,qr,started:Date.now()});
    }catch(err){if(version===generation.current)setError(messageOf(err));}finally{if(version===generation.current)setBusy("");}
  };
  const change=async(a:Account)=>{
    setBusy(a.id);setError("");setNotice("");generation.current++;setSession(null);
    try{await api.patch(`${BASE}/connector/accounts/${a.id}`,{enabled:!a.enabled});await refresh();setNotice(a.enabled?"Đã tạm dừng tài khoản. Phiên đăng nhập được giữ để kết nối lại.":"Đã bật kết nối. Bấm Kiểm tra kết nối sau vài giây.");}
    catch(err){setError(messageOf(err));}finally{setBusy("");}
  };
  const sync=async(id:string)=>{
    setBusy(id);setError("");setNotice("");
    try{await api.patch(`${BASE}/connector/accounts/${id}/listen`,{});await refresh();setNotice("Đã đồng bộ nhóm/DM đã duyệt. Chế độ trả lời tự động vẫn tắt.");}
    catch(err){setError(messageOf(err));}finally{setBusy("");}
  };
  return <ui.Card title="Tài khoản Zalo" aside={<ui.Button variant="secondary" disabled={loading||!!busy} onClick={()=>void load()}>Kiểm tra kết nối</ui.Button>}>
    {error&&<div role="alert"><ui.Notice tone="warning">{error}</ui.Notice></div>}
    {notice&&<div role="status"><ui.Notice>{notice}</ui.Notice></div>}
    <p className="cnb-muted" role="status">{loading?"Đang kiểm tra dịch vụ Zalo…":bridge?`Dịch vụ Zalo đã kết nối · ${bridge.running?"Cầu nối sẵn sàng":bridge.installed?"Cầu nối sẽ khởi động khi có tài khoản bật":"Cầu nối chưa được cài đặt"}`:"Chưa kết nối được dịch vụ Zalo. Bấm Kiểm tra kết nối để thử lại."}</p>
    <ol className="cnb-zalo-steps"><li>Thêm tên tài khoản.</li><li>Bấm Đăng nhập bằng QR.</li><li>Dùng Zalo trên điện thoại quét mã và xác nhận.</li></ol>
    <form className="cnb-zalo-form" onSubmit={e=>{e.preventDefault();void create();}}>
      <ui.Field label="Tên tài khoản Zalo" hint="Tên gợi nhớ trên web, ví dụ Trợ lý CNB."><ui.Input required value={label} onChange={e=>setLabel(e.target.value)} maxLength={100} placeholder="Trợ lý CNB"/></ui.Field>
      <label className="cnb-check"><input type="checkbox" checked={accepted} onChange={e=>setAccepted(e.target.checked)}/>Tôi dùng tài khoản riêng đã được cho phép và hiểu kết nối Zalo cá nhân không chính thức có thể bị gián đoạn hoặc khóa.</label>
      <ui.Button type="submit" busy={busy==="create"} disabled={loading||!bridge||!!busy||!label.trim()||!accepted}>Thêm tài khoản Zalo</ui.Button>
    </form>
    {!loading&&accounts.length===0&&<ui.Empty>Chưa có tài khoản Zalo. Điền tên và thêm tài khoản ở trên.</ui.Empty>}
    <div className="cnb-list cnb-sublist">{accounts.map(a=><section className="cnb-account" key={a.id}>
      <div className="cnb-row"><div><strong>{a.label}</strong><small>{!a.enabled?"Đã tạm dừng":a.running?"Đã đăng nhập · Đang kết nối":a.has_credentials?"Đã lưu phiên · Chưa kết nối":"Chưa đăng nhập"}</small><small>Đã duyệt {a.listen_group_ids.length} nhóm / {a.listen_user_ids.length} DM · {a.strict_admission?"Chỉ tiếp nhận hội thoại đã duyệt":"Cần kiểm tra quyền tiếp nhận"}</small>{a.warning&&<small>{a.warning}</small>}</div>
        <div className="cnb-actions">{a.channel==="zalo_personal"&&<ui.Button disabled={!!busy||!a.enabled} busy={busy===a.id} onClick={()=>void start(a.id)}>{a.has_credentials?"Đăng nhập lại bằng QR":"Đăng nhập bằng QR"}</ui.Button>}<ui.Button variant="secondary" disabled={!!busy} onClick={()=>void change(a)}>{a.enabled?"Tạm dừng":"Kết nối lại"}</ui.Button><ui.Button variant="secondary" disabled={!!busy} onClick={()=>void sync(a.id)}>Đồng bộ hội thoại đã duyệt</ui.Button></div></div>
      {session?.id===a.id&&<div className="cnb-qr"><div>{session.qr.qr_png_base64&&activeQr.has(session.qr.state)&&<img alt="Mã QR đăng nhập tài khoản Zalo" src={`data:image/png;base64,${session.qr.qr_png_base64}`}/>}</div><div><p role="status">{qrLabels[session.qr.state]||"Chưa xác định trạng thái đăng nhập."}</p><ui.Button variant="ghost" onClick={()=>{generation.current++;setSession(null);}}>Ẩn mã QR</ui.Button></div></div>}
      <small className="cnb-muted">Mã kết nối: zalo-{a.id}</small>
    </section>)}</div>
    <p className="cnb-muted">Đăng nhập không tự bật thu tin hay trả lời. Vào menu Nhóm Zalo & trả lời, chọn nhóm và bấm Lưu & áp dụng. Không khôi phục lịch sử trò chuyện cũ.</p>
  </ui.Card>;
}

export function ZaloPage(){return <div className="cnb-page space-y-4"><header className="cnb-header"><div><h1>Kết nối Zalo</h1><p className="cnb-muted">Thêm tài khoản, đăng nhập bằng QR và kiểm tra kết nối.</p></div><a href="#/p/cnb_assistant/zalo-groups">Chọn nhóm & bật trả lời →</a></header><AccountsPanel/></div>;}

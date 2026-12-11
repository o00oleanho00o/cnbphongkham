import {useCallback, useEffect, useState} from "react";
import {api, ui} from "./sdk";

interface Counts {projects: number; pending_events: number; open_tasks: number; inbox: number}
interface Project {id: string; title: string; customer: string; status: string; revision: number}
interface Task {id: string; title: string; state: string; due_at: string | null}
interface Event {id: string; project_id: string; sender_name: string; origin: string; status: string; received_at: string}
interface Snapshot {counts: Counts; projects: Project[]; tasks: Task[]; events: Event[]}

export function CnbPage() {
  const [data, setData] = useState<Snapshot | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [title, setTitle] = useState("");
  const load = useCallback(async () => {
    setError("");
    try {
      const [dashboard, projects, tasks, events] = await Promise.all([
        api.get<Counts>("/v1/plugins/cnb_assistant/dashboard"),
        api.get<{projects: Project[]}>("/v1/plugins/cnb_assistant/projects"),
        api.get<{tasks: Task[]}>("/v1/plugins/cnb_assistant/tasks"),
        api.get<{events: Event[]}>("/v1/plugins/cnb_assistant/events?limit=20"),
      ]);
      setData({counts: dashboard, projects: projects.projects, tasks: tasks.tasks, events: events.events});
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Không tải được dữ liệu."); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  const create = async () => {
    if (!title.trim()) return;
    setBusy(true); setError("");
    try { await api.post("/v1/plugins/cnb_assistant/projects", {title: title.trim()}); setTitle(""); await load(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Không tạo được project."); }
    finally { setBusy(false); }
  };
  if (error) return <ui.Card title="CNB Assistant"><div className="space-y-3"><ui.Notice tone="danger">{error}</ui.Notice><ui.Button onClick={() => void load()}>Thử lại</ui.Button></div></ui.Card>;
  if (!data) return <ui.Card title="CNB Assistant"><p role="status">Đang tải workspace…</p></ui.Card>;
  return <div className="space-y-4 cnb-page">
    <div className="cnb-header"><div><p className="cnb-eyebrow">PRIVATE OWNER WORKSPACE</p><h1>CNB Assistant</h1><p className="cnb-muted">Dữ liệu có scope; nội dung Zalo chỉ được giữ sau khi project và thread được owner cho phép.</p></div><ui.Button variant="secondary" onClick={() => void load()}>Làm mới</ui.Button></div>
    <div className="cnb-grid">{[["Project", data.counts.projects], ["Sự kiện chờ xử lý", data.counts.pending_events], ["Việc đang mở", data.counts.open_tasks], ["Action Inbox", data.counts.inbox]].map(([label, value]) => <ui.Card key={String(label)}><div className="cnb-metric"><span>{label}</span><strong>{value}</strong></div></ui.Card>)}</div>
    <div className="cnb-columns">
      <ui.Card title="Projects" aside={<span className="cnb-muted">{data.projects.length} project</span>}>
        <div className="cnb-create"><label htmlFor="cnb-project-title">Project mới</label><div className="cnb-create-row"><input id="cnb-project-title" value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Ví dụ: CNB NEXT"/><ui.Button busy={busy} disabled={!title.trim()} onClick={() => void create()}>Tạo</ui.Button></div></div>
        {data.projects.length === 0 ? <ui.Empty>Chưa có project. Tạo project để bắt đầu phân scope.</ui.Empty> : <div className="cnb-list">{data.projects.map((project) => <div className="cnb-row" key={project.id}><div><strong>{project.title}</strong><small>{project.customer || "Chưa gắn customer"}</small></div><ui.Badge tone={project.status === "active" ? "success" : "neutral"}>{project.status}</ui.Badge></div>)}</div>}
      </ui.Card>
      <ui.Card title="Việc cần chú ý"><div className="cnb-list">{data.tasks.length === 0 ? <ui.Empty>Không có task. Task từ request/import sẽ hiển thị ở đây.</ui.Empty> : data.tasks.slice(0, 8).map((task) => <div className="cnb-row" key={task.id}><div><strong>{task.title}</strong><small>{task.due_at ? new Date(task.due_at).toLocaleString("vi-VN") : "Chưa có hạn"}</small></div><ui.Badge tone={task.state === "reported_done" ? "warning" : "neutral"}>{task.state}</ui.Badge></div>)}</div></ui.Card>
    </div>
    <ui.Card title="Ingress gần đây"><div className="cnb-list">{data.events.length === 0 ? <ui.Empty>Chưa có sự kiện được cấp quyền. Unknown group/DM không được lưu body.</ui.Empty> : data.events.map((event) => <div className="cnb-row" key={event.id}><div><strong>{event.sender_name || "Không rõ người gửi"}</strong><small>{event.origin} · {new Date(event.received_at).toLocaleString("vi-VN")}</small></div><ui.Badge tone={event.status === "pending" ? "warning" : "success"}>{event.status}</ui.Badge></div>)}</div></ui.Card>
  </div>;
}

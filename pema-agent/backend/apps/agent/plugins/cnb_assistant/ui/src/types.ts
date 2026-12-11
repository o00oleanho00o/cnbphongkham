export const BASE = "/v1/plugins/cnb_assistant";
export interface Project {id: string; title: string; customer: string; status: string; revision: number; retention_days: number | null}
export interface Counts {projects: number; pending_events: number; open_tasks: number; inbox: number}
export interface Source {id: string; title: string; format: string; content_hash: string; revision: number}
export interface Preview extends Source {lines: {line: number; quote: string; speaker_status: string}[]; has_more: boolean; page: number}
export interface Fact {id: string; source_id: string; statement: string; quote: string; line: number; kind: string; status: string; revision: number}
export interface Task {id: string; project_id: string; title: string; state: string; kind:string; due_at: string | null; revision: number; assignee_id: string | null; allowed_transitions:string[]}
export interface Person {id: string; name: string; aliases: string; revision: number}
export const messageOf = (error: unknown) => error instanceof Error ? error.message : "Có lỗi, vui lòng thử lại.";
export const taskLabels: Record<string,string> = {open:"Cần làm",in_progress:"Đang làm",waiting:"Đang chờ",deferred:"Tạm hoãn",reported_done:"Báo xong · chờ duyệt",completed:"Đã xác nhận xong",canceled:"Đã hủy"};

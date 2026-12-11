export const BASE = "/v1/plugins/cnb_assistant";
export interface Project {id: string; title: string; customer: string; status: string; revision: number; retention_days: number | null;timezone?:string}
export interface ReportRef {id:string;project_id:string;revision:number;label:string;project_title?:string}
export interface Counts {projects: number; pending_events: number; open_tasks: number; inbox: number}
export interface Source {id: string; title: string; format: string; content_hash: string; revision: number; line_count?:number; chunk_count?:number; character_count?:number; indexed_at?:string|null}
export interface Preview extends Source {lines: {line: number; quote: string; speaker_status: string}[]; has_more: boolean; page: number;total_lines:number;character_count:number}
export interface Citation {source_id:string;title:string;line_start:number;line_end:number;source_hash:string}
export interface Passage extends Citation {quote:string;status:string}
export interface Fact {id: string; source_id: string; statement: string; quote: string; line: number; line_end?:number|null;kind: string; status: string; revision: number;source_title?:string;source_hash?:string;corrected_by_owner?:boolean}
export interface Task {id: string; project_id: string; title: string; state: string; kind:string; due_at: string | null; revision: number; assignee_id: string | null; allowed_transitions:string[]}
export interface Person {id: string; name: string; aliases: string; revision: number}
export const messageOf = (error: unknown) => error instanceof Error ? error.message : "Có lỗi, vui lòng thử lại.";
export const taskLabels: Record<string,string> = {open:"Cần làm",in_progress:"Đang làm",waiting:"Đang chờ",deferred:"Tạm hoãn",reported_done:"Báo xong · chờ duyệt",completed:"Đã xác nhận xong",canceled:"Đã hủy"};

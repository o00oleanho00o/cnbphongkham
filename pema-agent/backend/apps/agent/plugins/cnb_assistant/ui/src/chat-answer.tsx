import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type {Citation} from "./types";

export function ChatAnswer({text,citations=[]}:{text:string;citations?:Citation[]}){
 let readable=text;
 for(const citation of citations){
   readable=readable.replaceAll(`\`source_id: ${citation.source_id}\``,'').replaceAll(`\`${citation.source_id}\``,'').replaceAll(citation.source_id,citation.title);
 }
 readable=readable.replaceAll('confirmed_facts','tri thức đã xác nhận').replaceAll('source_id','nguồn').replace(/ —\s*\./g,'.');
 return <div className="cnb-markdown"><ReactMarkdown skipHtml remarkPlugins={[remarkGfm]} components={{
   img:({alt})=><span>{alt?`[Hình ảnh: ${alt}]`:'[Hình ảnh không được tải tự động]'}</span>,
   a:({href,children})=>href&&/^https?:\/\//i.test(href)?<a href={href} target="_blank" rel="noopener noreferrer">{children}</a>:<span>{children}</span>,
   table:({children})=><div className="cnb-table-scroll"><table>{children}</table></div>,
 }}>{readable}</ReactMarkdown></div>;
}

import {useEffect,useState} from "react";
import {api,ui} from "./sdk";
import {BASE,messageOf,type Person} from "./types";

export function PersonSelect({label,value,onChange}:{label:string;value:string;onChange:(value:string)=>void}) {
  const [query,setQuery]=useState("");const [people,setPeople]=useState<Person[]>([]);const [error,setError]=useState("");
  useEffect(()=>{
    let current=true;
    const timer=setTimeout(()=>{void api.get<{people:Person[]}>(`${BASE}/people?q=${encodeURIComponent(query)}`).then(result=>{if(current){setPeople(result.people);setError("");}}).catch(err=>{if(current)setError(messageOf(err));});},250);
    return()=>{current=false;clearTimeout(timer);};
  },[query]);
  return <div className="space-y-2"><ui.Field label={`Tìm person cho ${label}`}><ui.Input value={query} onChange={e=>{setQuery(e.target.value);onChange("");}} maxLength={200} placeholder="Tìm theo tên hoặc alias"/></ui.Field><ui.Field label={label}><select value={value} onChange={e=>onChange(e.target.value)}><option value="">Chưa xác định</option>{people.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></ui.Field>{error&&<p role="alert">{error}</p>}</div>;
}

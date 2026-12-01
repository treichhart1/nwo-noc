import {useState} from 'react'
function EvidenceBranch({value}:{value:Record<string,unknown>|unknown[]}){const[open,S]=useState(false);return <details onToggle={e=>S(e.currentTarget.open)}><summary>{Array.isArray(value)?value.length+' recorded items':Object.keys(value).length+' recorded fields'}</summary>{open&&<Evidence value={value}/>}</details>}
/** Read-only projection of the supplied evidence. No inferred values or transformed units. */
export default function Evidence({value,label='Recorded evidence'}:{value:unknown;label?:string}){
 const[limit,L]=useState(12)
 function scalar(v:unknown){return v===null||v===undefined?'Unavailable':typeof v==='boolean'?(v?'Yes':'No'):String(v)}
 const object=value!==null&&typeof value==='object'
 const entries=object?Object.entries(value as Record<string,unknown>):[]
 return <div className="noc-evidence" aria-label={label}>{object?<><dl>{entries.slice(0,limit).map(([k,v])=><div key={k}><dt>{Array.isArray(value)?'Record '+(Number(k)+1):k.replaceAll('_',' ')}</dt><dd>{v!==null&&typeof v==='object'?<EvidenceBranch value={v as Record<string,unknown>}/>:scalar(v)}</dd></div>)}</dl>{entries.length>limit&&<button type="button" onClick={()=>L(limit+12)}>Show more recorded fields ({entries.length-limit} remaining)</button>}</>:<p>{scalar(value)}</p>}<details><summary>Advanced source JSON</summary><pre>{JSON.stringify(value,null,2)??'Unavailable'}</pre></details></div>
}

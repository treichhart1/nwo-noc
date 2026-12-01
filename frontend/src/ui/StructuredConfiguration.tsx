import {useId,useState} from 'react'

export type ConfigField={key:string;label:string;kind?:'text'|'password'|'number'|'boolean'|'list'|'secret-area';required?:boolean;options?:string[];min?:number;max?:number;pattern?:string;help?:string}
function read(root:any,path:string){return path.split('.').reduce((v,k)=>v&&typeof v==='object'?v[k]:undefined,root)}
function patch(root:any,path:string,value:unknown):any{const [key,...rest]=path.split('.');return {...root,[key]:rest.length?patch(root?.[key]&&typeof root[key]==='object'?root[key]:{},rest.join('.'),value):value}}

/** Form serialization only: server contracts remain authoritative; never fetch stored secrets. */
export default function StructuredConfiguration({value,onChange,fields,label,secret=false}:{value:string;onChange:(value:string)=>void;fields:ConfigField[];label:string;secret?:boolean}){
 const [advanced,setAdvanced]=useState(false)
 const helpPrefix=useId()
 let record:any={};let malformed=false
 try{record=value?JSON.parse(value):{};if(!record||Array.isArray(record)||typeof record!=='object'){record={};malformed=true}}catch{malformed=true}
 function change(key:string,v:unknown){onChange(JSON.stringify(patch(record,key,v),null,2))}
 return <fieldset className="noc-config-editor"><legend>{secret?'Write-only credentials':'Reviewed configuration'}</legend><p className="noc-form-help">{secret?'Enter new values only. Stored credentials are never loaded into this form.':'Fields serialize the existing API contract. Saving does not authorize live delivery.'}</p>
 <button type="button" className="noc-text-button" aria-expanded={advanced} onClick={()=>setAdvanced(!advanced)}>{advanced?'Use structured fields':'Advanced JSON editor'}</button>
 {advanced?<label>{label}{secret?<input aria-label={label} type="password" autoComplete="new-password" value={value} onChange={e=>onChange(e.target.value)} required/>:<textarea aria-label={label} value={value} onChange={e=>onChange(e.target.value)} required/>}</label>:<div className="noc-form-grid">{fields.map(f=>{
  const v=read(record,f.key),required=f.required
  return <label key={f.key} className={f.kind==='boolean'?'noc-check':''}>{f.kind==='boolean'?<><input aria-label={f.label} aria-describedby={f.help?helpPrefix+f.key:undefined} type="checkbox" checked={v===true} onChange={e=>change(f.key,e.target.checked)}/>{f.label}</>:<>{f.label}{f.options?<select aria-label={f.label} aria-describedby={f.help?helpPrefix+f.key:undefined} value={v??''} required={required} onChange={e=>change(f.key,!f.required&&e.target.value===''?undefined:e.target.value)}><option value="">Select…</option>{f.options.map(o=><option key={o}>{o}</option>)}</select>:f.kind==='list'?<textarea aria-label={f.label} aria-describedby={f.help?helpPrefix+f.key:undefined} required={required} value={Array.isArray(v)?v.join('\n'):''} placeholder="One approved value per line" onChange={e=>change(f.key,e.target.value.split('\n').map(s=>s.trim()).filter(Boolean))}/>:f.kind==='secret-area'?<textarea aria-label={f.label} aria-describedby={f.help?helpPrefix+f.key:undefined} autoComplete="off" spellCheck={false} required={required} value={v??''} onChange={e=>change(f.key,e.target.value)}/>:<input aria-label={f.label} aria-describedby={f.help?helpPrefix+f.key:undefined} type={f.kind==='password'?'password':f.kind==='number'?'number':'text'} autoComplete={secret?'new-password':'off'} required={required} min={f.min} max={f.max} pattern={f.pattern} value={v??''} onChange={e=>change(f.key,f.kind==='number'?(e.target.value===''?null:Number(e.target.value)):e.target.value)}/>}</>}{f.help&&<small id={helpPrefix+f.key} className="noc-form-help">{f.help}</small>}</label>
 })}</div>}{malformed&&<p role="alert">Configuration must be a JSON object. Correct the advanced input before saving.</p>}</fieldset>
}

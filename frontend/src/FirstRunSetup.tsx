import {useState} from 'react'

const steps=[
 {id:'access',title:'Private administrator access',text:'Use the administrator created by the secure installer. Verify the private dashboard address, reviewed TLS certificate and approved SSH/VPN access. Never put passwords or private keys in this guide.',links:[]},
 {id:'inventory',title:'Sites and devices',text:'Create synthetic towers, POPs and device records first. Reuse stable inventory identifiers; do not enable live collectors.',links:[['sites','Towers and POPs'],['devices','Device inventory'],['equipment','Equipment inventory']]},
 {id:'topology',title:'Topology and IPAM',text:'Document infrastructure dependencies and approved address assignments. Keep discovery observations separate from reconciled assignments.',links:[['topology','Network topology'],['ipam','AI IPAM']]},
 {id:'monitoring',title:'Monitoring and integration readiness',text:'Review freshness, supported metrics and missing evidence. Unknown telemetry is not healthy. Native connections require separate authorization.',links:[['operations','Network operations'],['customerHealth','Customer Health']]},
 {id:'customers',title:'Synthetic customer associations',text:'Review canonical customer and service mappings using synthetic records. Powercode remains authoritative; unverified native access stays disabled.',links:[['customers','Customer impact'],['applications','Customer applications']]},
 {id:'communications',title:'Branding and communication preferences',text:'Configure existing scoped templates and channel settings. Keep live SMS, email, Slack and public publication disabled. Reviewing this step grants no delivery approval.',links:[['notifications','Notification settings'],['customerStatus','Customer communications']]},
 {id:'recovery',title:'Backup, recovery and final health',text:'Review the existing backup timer, public encryption recipient, independent key custody and private backup destination. Verify a restore and service health using the installation handbook. This browser cannot attest host backups, storage durability or off-site recovery.',links:[]},
] as const

export default function FirstRunSetup({role,username}:{role:string,username:string}){
 const key=`noc.setup.review.v1.${username}`
 const [reviewed,setReviewed]=useState<string[]>(()=>{try{const data=JSON.parse(localStorage.getItem(key)||'[]');return Array.isArray(data)&&data.length<=steps.length?data.filter((v:unknown):v is string=>typeof v==='string'&&steps.some(s=>s.id===v)):[]}catch{return []}})
 const [index,setIndex]=useState(0),[error,setError]=useState('')
 const [expanded,setExpanded]=useState(()=>!steps.every(s=>reviewed.includes(s.id)))
 if(role!=='admin')return null
 const step=steps[index],checked=reviewed.includes(step.id),complete=steps.every(s=>reviewed.includes(s.id))
 function toggle(value:boolean){const next=value?[...new Set([...reviewed,step.id])]:reviewed.filter(v=>v!==step.id);setReviewed(next);try{localStorage.setItem(key,JSON.stringify(next));setError('')}catch{setError('Browser review progress could not be saved; configuration and permissions are unaffected.')}}
 return <details className="panel" open={expanded} onToggle={e=>setExpanded(e.currentTarget.open)} aria-label="First-time setup guide"><summary><strong>First-time setup guide</strong> · {steps.filter(s=>reviewed.includes(s.id)).length}/{steps.length} reviewed</summary>
  <p>Follow the existing configuration workflows. This is browser-local review progress, not server configuration, service activation or production approval.</p>
  <nav aria-label="Setup steps" className="toolbar" style={{display:'flex',flexWrap:'wrap',gap:8}}>{steps.map((s,n)=><button key={s.id} aria-current={index===n?'step':undefined} onClick={()=>setIndex(n)}>{n+1}. {s.title}</button>)}</nav>
  <h2 aria-live="polite">{index+1}. {step.title}</h2><p>{step.text}</p>
  <div className="toolbar" style={{display:'flex',flexWrap:'wrap',gap:12}}>{step.links.map(([route,label])=><a key={route} href={`/?workspace=${route}`}>{label}</a>)}</div>
  <label><input type="checkbox" checked={checked} onChange={e=>toggle(e.target.checked)}/> I reviewed this setup step</label>
  <div className="toolbar" style={{display:'flex',flexWrap:'wrap',gap:8}}><button disabled={index===0} onClick={()=>setIndex(index-1)}>Previous setup step</button>{index<steps.length-1?<button disabled={!checked} onClick={()=>setIndex(index+1)}>Next setup step</button>:<button disabled={!complete} onClick={()=>setExpanded(false)}>Finish setup review</button>}</div>
  {error&&<p role="alert">{error}</p>}{complete&&<p role="status">Setup review completed in this browser. Integration, backup and release approval gates remain independent.</p>}
 </details>
}

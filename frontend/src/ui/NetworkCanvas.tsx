import {useState} from 'react'
import {Crosshair, Minus, Plus, RadioTower} from 'lucide-react'
import {checkedState, finite, siteId} from './dashboardEvidence'

type Props={sites:any[];links:any[];devices:any[];geographic?:boolean;focus:(id:number)=>void}
export default function NetworkCanvas({sites,links,devices,geographic=false,focus}:Props){
 const [selected,setSelected]=useState<number|null>(null),[zoom,setZoom]=useState(1)
 const valid=geographic?sites.filter(s=>finite(s.latitude)!==null&&finite(s.longitude)!==null&&Math.abs(s.latitude)<=90&&Math.abs(s.longitude)<=180):sites
 const shown=valid.slice(0,40),ids=new Set(shown.map(s=>s.id)),paths=links.filter(l=>ids.has(l.a_site_id)&&ids.has(l.z_site_id))
 const xs=shown.map(s=>s.longitude),ys=shown.map(s=>s.latitude)
 const minX=Math.min(...xs),maxX=Math.max(...xs),minY=Math.min(...ys),maxY=Math.max(...ys)
 const points=new Map(shown.map((s,i)=>[s.id,geographic?{x:75+(maxX===minX?325:(s.longitude-minX)/(maxX-minX)*650),y:230-(maxY===minY?95:(s.latitude-minY)/(maxY-minY)*190)}:{x:400+Math.cos(i/Math.max(1,shown.length)*Math.PI*2-Math.PI/2)*310,y:135+Math.sin(i/Math.max(1,shown.length)*Math.PI*2-Math.PI/2)*103}]))
 const chosen=shown.find(s=>s.id===selected), monitored=chosen?devices.filter(d=>siteId(d)===chosen.id&&d.monitor_enabled):[]
 return <div className="noc-network-canvas"><div className="noc-canvas-controls"><span>{geographic?'SITE COORDINATES':'DOCUMENTED CONNECTIONS'}</span><div><button aria-label={geographic?'Zoom geographic overview in':'Zoom topology in'} onClick={()=>setZoom(Math.min(2,zoom+.25))} disabled={zoom>=2}><Plus size={13}/></button><button aria-label={geographic?'Zoom geographic overview out':'Zoom topology out'} onClick={()=>setZoom(Math.max(1,zoom-.25))} disabled={zoom<=1}><Minus size={13}/></button><button aria-label={geographic?'Reset geographic overview':'Reset topology'} onClick={()=>{setZoom(1);setSelected(null)}}><Crosshair size={13}/></button></div></div>
 {!shown.length?<div className="noc-canvas-empty">{geographic?'No valid site coordinates in this scope.':'No documented sites in this scope.'}<small>No locations or links are inferred.</small></div>:<svg viewBox="0 0 800 270" role="group" aria-label={geographic?'Geographic site overview':'Interactive documented topology'}>
 <defs><pattern id={geographic?'noc-geo-grid':'noc-link-grid'} width="40" height="30" patternUnits="userSpaceOnUse"><path d="M 40 0 L 0 0 0 30" fill="none" stroke="currentColor" strokeWidth=".5"/></pattern></defs><rect width="800" height="270" fill={`url(#${geographic?'noc-geo-grid':'noc-link-grid'})`} className="noc-grid-lines"/>
 {geographic&&<><text x="18" y="25" className="noc-map-axis">N ↑</text><text x="16" y="258" className="noc-map-axis">{minX.toFixed(3)}°</text><text x="690" y="258" className="noc-map-axis">{maxX.toFixed(3)}°</text></>}
 <g transform={`translate(${400*(1-zoom)} ${135*(1-zoom)}) scale(${zoom})`}>
 {paths.map(l=>{const a=points.get(l.a_site_id)!,z=points.get(l.z_site_id)!;return <line key={l.id} x1={a.x} y1={a.y} x2={z.x} y2={z.y} className={`noc-topology-edge ${['down','offline'].includes(l.status)?'is-down':''}`}><title>{l.name}: {l.status||'unknown'}; {l.capacity_mbps==null?'capacity unavailable':`${l.capacity_mbps} Mbps documented capacity`}</title></line>})}
 {shown.map((s,i)=>{const p=points.get(s.id)!,ds=devices.filter(d=>siteId(d)===s.id&&d.monitor_enabled);const state=ds.some(d=>checkedState(d)==='down')?'down':ds.length&&ds.every(d=>checkedState(d)==='up')?'up':'unknown';return <g key={s.id} role="button" tabIndex={0} aria-label={`Inspect ${s.name}`} aria-pressed={selected===s.id} onClick={()=>setSelected(s.id)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setSelected(s.id)}}} className={`noc-map-node ${state} ${selected===s.id?'selected':''}`}><title>{s.name}: {state==='unknown'?'unverified':state}; {ds.length} loaded monitored devices</title><circle cx={p.x} cy={p.y} r={selected===s.id?8:5}/>{(shown.length<=12||i%5===0||selected===s.id)&&<text x={p.x} y={p.y+(p.y>220?-13:19)} textAnchor="middle">{s.name.length>22?s.name.slice(0,21)+'…':s.name}</text>}</g>})}
 </g></svg>}
 <div className="noc-map-legend"><span><i data-tone="good"/>Recent up</span><span><i data-tone="danger"/>Recent down</span><span><i/>Unverified</span><small>{shown.length}/{valid.length} sites · {paths.length} paths</small></div>
 <div className="noc-map-selection" aria-live="polite">{chosen?<><RadioTower size={15}/><span><b>{chosen.name}</b><small>{monitored.length} loaded monitored devices{geographic?` · ${chosen.latitude}, ${chosen.longitude}`:''}</small></span><button className="noc-text-button" onClick={()=>focus(chosen.id)}>Filter this site →</button></>:<span>Select a site with mouse or keyboard.{geographic?' Coordinates only; no basemap, service coverage or distance claim.':' Layout shows relationships, not geographic distance. Colors use loaded monitored devices only.'}</span>}</div>
 </div>
}

import {Activity, ArrowRight, Bell, Cable, ChevronRight, CircleHelp, Clock3, Link2, RadioTower, Server, ShieldAlert, Sparkles, Users} from 'lucide-react'
import {CSSProperties, ReactNode} from 'react'
import OperationalReadiness from '../OperationalReadiness'
import RFOverview from '../RFOverview'

function Tag({children,tone='neutral'}:{children:ReactNode;tone?:string}){return <span className="noc-tag" data-tone={tone}><i className="noc-tag-dot"/>{children}</span>}
function Panel({title,note,action,children}:{title:string;note?:string;action?:ReactNode;children:ReactNode}){return <section className="noc-panel"><div className="noc-panel-heading"><div><h2>{title}</h2>{note&&<p>{note}</p>}</div>{action}</div>{children}</section>}
function Metric({title,value,note,icon,tone,tag}:{title:string;value:ReactNode;note:string;icon:ReactNode;tone?:string;tag?:string}){return <article className="noc-metric"><div className="noc-metric-head"><span>{title}</span>{icon}</div><div className="noc-metric-value">{value}</div><div className="noc-metric-foot">{tag&&<Tag tone={tone}>{tag}</Tag>}<span>{note}</span></div></article>}
export default function Overview({dash,monitoring,events,alerts,sites,links,devices,incidents,go}:{dash:any;monitoring:any;events:any[];alerts:any[];sites:any[];links:any[];devices:any[];incidents:any[];go:(page:any)=>void}){
  const cutoff=Date.now()-15*60*1000
  const freshUp=monitoring?.fresh_up_devices??null, freshDown=monitoring?.fresh_down_devices??null, enabled=monitoring?.enabled_devices??null
  const unverified=enabled===null?null:Math.max(0,enabled-(freshUp??0)-(freshDown??0))
  const rate=enabled&&freshUp!==null?Math.floor(freshUp/enabled*1000)/10:null
  const active=incidents.filter(i=>!['resolved','closed','cancelled'].includes(i.status))
  const affected=active.reduce((n,i)=>n+(Number(i.customer_impact)||0),0)
  const attention=devices.filter(d=>d.monitor_enabled).map(d=>{
    const at=Date.parse(d.monitor_last_checked_at||'')
    const reason=!Number.isFinite(at)?'Never checked':at> Date.now()+60000?'Future timestamp':at<cutoff?'Stale check':d.monitor_status==='down'?'Recently down':null
    return {...d,reason}
  }).filter(d=>d.reason).sort((a,b)=>(a.reason==='Recently down'?-1:1)-(b.reason==='Recently down'?-1:1)||a.name.localeCompare(b.name))
  const lowest=[...sites].filter(s=>s.device_count>0).sort((a,b)=>a.health_score-b.health_score).slice(0,5)
  const open=(label:string,page:string)=><button className="noc-text-button" onClick={()=>go(page)}>{label}<ChevronRight size={13}/></button>
  return <div className="noc-overview">
    <div className="noc-status-strip"><ShieldAlert size={17}/><span><b>Evidence before action</b><span className="noc-muted">Imported inventory and recent monitoring are separate. Unknown or stale readings do not establish healthy service.</span></span>{open('View readiness','settings')}</div>
    <div className="noc-stat-grid">
      <Metric title="Recently checked up" value={freshUp??'—'} note={enabled===null?'Monitoring unavailable':`of ${enabled} enabled devices`} icon={<Server/>} tone={freshUp===null?"neutral":"good"} tag={freshUp===null?'Unavailable':'Within 15m'}/>
      <Metric title="Recently checked down" value={freshDown??'—'} note="Verify impact before escalation" icon={<Activity/>} tone={freshDown?'danger':'neutral'} tag={freshDown===null?'Unavailable':'Within 15m'}/>
      <Metric title="Active incidents" value={active.length} note={`${alerts.length} loaded alert conditions`} icon={<Bell/>} tone={active.length?'warning':'neutral'} tag={active.length?'Needs review':'Recorded'}/>
      <Metric title="Documented subscribers" value={dash.subscribers??'—'} note="Inventory count; not live service proof" icon={<Users/>} tag={`${dash.sites??'—'} towers / POPs`}/>
    </div>
    <div className="noc-dash-grid">
      <Panel title="Network health" note="Enabled-device reachability · 15-minute freshness window" action={<Tag tone={unverified?'warning':'neutral'}>{unverified===null?'Unavailable':`${unverified} unverified`}</Tag>}>
        <div className="noc-health-body"><div className="noc-health-donut" role="img" aria-label={rate===null?'Recent reachability unavailable':`${freshUp} up, ${freshDown} down, ${unverified} unverified of ${enabled} enabled devices`} style={{'--up-angle':`${enabled?(freshUp??0)/enabled*360:0}deg`,'--down-angle':`${enabled?((freshUp??0)+(freshDown??0))/enabled*360:0}deg`} as CSSProperties}><div><b>{rate===null?'—':rate+'%'}</b><small>recently checked up</small></div></div><div className="noc-health-legend"><div><i className="noc-legend-dot good"/>Recently up<b>{freshUp??'—'}</b></div><div><i className="noc-legend-dot danger"/>Recently down<b>{freshDown??'—'}</b></div><div><i className="noc-legend-dot"/>Unverified / stale<b>{unverified??'—'}</b></div><div><i className="noc-legend-dot"/>Monitoring disabled<b>{enabled===null?'—':Math.max(0,dash.total_devices-enabled)}</b></div></div></div>
        <p className="noc-evidence-note">{monitoring?.last_check_at?`Latest recorded check: ${new Date(monitoring.last_check_at).toLocaleString()}.`:'No completed monitoring timestamp available.'} {monitoring?.never_checked_devices??'Unknown'} never checked. Imported inventory: {dash.active_devices} active / {dash.offline_devices} offline flags.</p>
        <div className="noc-telemetry-grid"><div>Reported latency<b>{monitoring?.average_latency_ms==null?'—':monitoring.average_latency_ms+' ms'}</b><small>API average may include older samples</small></div><div>Core / backhaul traffic<b>Unavailable</b><small>No measured bandwidth feed in this response</small></div><div>Packet loss<b>Unavailable</b><small>No verified loss measurement</small></div></div>
      </Panel>
      <Panel title="Monitoring attention" note="Review evidence before identifying an outage" action={open('View devices','devices')}>
        {attention.length?attention.slice(0,4).map(d=><article className="noc-attention-row" key={d.id}><span className={`noc-attention-symbol ${d.reason==='Recently down'?'danger':''}`}>{d.reason==='Recently down'?<ShieldAlert size={14}/>:<Clock3 size={14}/>}</span><div><b>{d.name}</b><small>{d.site_name||'Unassigned site'} · {d.reason}</small></div><Tag tone={d.reason==='Recently down'?'danger':'warning'}>{d.reason==='Recently down'?'Down':'Review'}</Tag></article>):<div className="noc-panel-empty">{enabled===null?'Monitoring evidence unavailable.':enabled===0?'No enabled monitoring devices. No health conclusion.':'No attention conditions in the loaded devices.'}</div>}
        <div className="noc-panel-bottom">{attention.length} conditions in {devices.length} loaded inventory records. The API may return a bounded subset.</div>
      </Panel>
    </div>
    <div className="noc-dash-grid">
      <Panel title="Tower & POP overview" note="Lowest imported reachability first · not a live availability SLA" action={open('Tower health','towerHealth')}>
        {lowest.length?lowest.map(s=><article className="noc-tower-row" key={s.id}><div><b>{s.name}</b><small>{s.device_count} devices · {s.customer_count} documented subscribers</small></div><div className="noc-meter"><i style={{width:Math.max(0,Math.min(100,s.health_score))+'%'}}/></div><strong>{s.health_score}%</strong></article>):<div className="noc-panel-empty">No populated tower inventory available.</div>}
        <div className="noc-inventory-line"><span><b>{dash.sites}</b> towers / POPs</span><span><b>{dash.sectors}</b> sectors</span><span><b>{dash.total_devices}</b> devices</span></div>
      </Panel>
      <Panel title="Backhaul & topology" note="Documented relationships · capacity is not measured throughput" action={open('Topology','topology')}>
        {links.length?links.slice(0,4).map(l=><article className="noc-link-row" key={l.id}><Cable/><div><b>{l.name}</b><small>{l.a_site_name||'Unknown endpoint'} → {l.z_site_name||'Unknown endpoint'}</small><small>{l.capacity_mbps==null?'Capacity unavailable':`${l.capacity_mbps} Mbps documented capacity`}</small></div><Tag tone={['offline','down'].includes(l.status)?'danger':'neutral'}>{l.status||'Unknown'}</Tag></article>):<div className="noc-panel-empty">No documented links available.</div>}
        <div className="noc-inventory-line"><span><b>{dash.links}</b> documented links</span>{open('Review capacity','networkAnalytics')}</div>
      </Panel>
    </div>
    <div className="noc-dash-grid">
      <Panel title="Recent operational events" note="Loaded unacknowledged monitoring events and active alerts" action={open('Alert center','alerts')}>
        {[...events.map(e=>({key:'event-'+e.id,title:e.message||e.title||e.event_type||'Monitoring event',at:e.created_at||e.occurred_at})),...alerts.map(a=>({key:'alert-'+a.id,title:a.title,at:a.created_at}))].sort((a,b)=>(Date.parse(b.at)||0)-(Date.parse(a.at)||0)).slice(0,5).map(e=><article className="noc-event-row" key={e.key}><span><Activity size={14}/></span><div><p>{e.title}</p><small>{e.at?new Date(e.at).toLocaleString():'Timestamp unavailable'}</small></div></article>)}
        {!events.length&&!alerts.length&&<div className="noc-panel-empty">No events returned. This does not establish healthy collection.</div>}
      </Panel>
      <Panel title="Investigation & service impact" note="Advisory review · no automatic remediation" action={<Sparkles size={15} className="noc-muted"/>}>
        <div className="noc-advisory"><CircleHelp size={21}/><h3>Start with verified evidence</h3><p>{active.length} open recorded incidents; {affected} summed incident impact estimates. Overlapping customers may be counted more than once.</p><ul><li>{unverified===null?'Freshness evidence unavailable.':`${unverified} enabled devices do not have a recent verified up/down reading.`}</li><li>Tower utilization and AI recommendations are unavailable in the overview response. Open the source module for supporting evidence.</li></ul><div style={{display:'flex',gap:12,flexWrap:'wrap'}}>{open('RF diagnostics','rf')}{open('Customer impact','customers')}</div></div>
      </Panel>
    </div>
    <div className="noc-dash-grid">
      <Panel title="Active alerts" note="Existing alert conditions; distinct from correlated incidents" action={open('All alerts','alerts')}>
        {alerts.slice(0,5).map(a=><article className="noc-attention-row" key={a.id}><span className="noc-attention-symbol"><Bell size={14}/></span><div><b>{a.title}</b><small>{a.site_name||'Unassigned'} · {a.severity}</small></div></article>)}
        {!alerts.length&&<div className="noc-panel-empty">No active alerts in the loaded response.</div>}
      </Panel>
      <div className="noc-source-details"><OperationalReadiness compact/><RFOverview openDiagnostics={()=>go('rf')}/></div>
    </div>
  </div>
}

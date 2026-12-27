import {ReactNode, useEffect, useState} from 'react'
import {request} from './lib/api'
import Table from './ui/Table'
import TimeSeries, {measured, SeriesLine, SeriesPoint, stamp} from './ui/TimeSeries'
import './ui/monitoring.css'

type Maintenance = {reference: string; reason: string} | null
type Collector = {kind: string; enabled: boolean; interval_seconds: number; last_success_at: string | null; consecutive_failures: number; error: string | null}
type Row = {id: number; name: string; vendor: string | null; model: string | null; role: string | null; firmware: string | null; site_id: number | null; collectors: Collector[]; alerts: Record<string, number>; maintenance: Maintenance; reachability: string | null; reachability_freshness: string; loss_percent: number | null; latency_ms: number | null; management: string; management_freshness: string; cpu_percent: number | null; memory_percent: number | null; uptime_seconds: number | null; interfaces_up: number | null; interfaces_total: number | null}
type Rates = Record<string, number | null | undefined>
type Interface = {key: string; label: string; state: string; admin: string | null; oper: string | null; speed_bps: number | null; counter_bits: number | null; changes_1h: number | null; rates: Rates; rate_state: string; source: string; freshness: string}
type Routing = {device_id?: number; device?: string; protocol: string; peer: string; state: string; status: string | null; remote_as: number | null; established_seconds: number | null; prefixes?: number | null; source: string; freshness: string; last_up_at: number | null; changes?: {at: number; from: string; to: string}[]; changes_24h?: number}
type Detail = {id: number; name: string; vendor: string | null; model: string | null; role: string | null; firmware: string | null; site_id: number | null; site_name: string | null; collectors: Collector[]; sources: Record<string, {freshness: string; observed_at: string | null; system?: Record<string, string | number | null>}>; interfaces: Interface[]; routing: Routing[]; power: Record<string, string | number | boolean>; environment: Record<string, number | boolean>; sensors: {role: string; label: string; state: string; value: number | boolean | null}[]; ups: Record<string, any> | null; reachability: Record<string, any> | null; maintenance: Maintenance; alerts: {id: number; series: string; rule: string; severity: string; state: string; first_seen_at: string; maintenance: Maintenance}[]}
type History = {fields: string[]; points: SeriesPoint[]; samples: number; averaged: boolean; truncated: boolean; note: string}

const words = (value: string | null | undefined) => value ? value.replace(/_/g, ' ') : 'not recorded'
const tone: Record<string, string> = {fresh: 'good', up: 'good', responding: 'good', reading: 'good', established: 'good', full: 'good', critical: 'bad', down: 'bad', not_responding: 'bad', active: 'bad', stale: 'warn', warning: 'warn', degraded: 'warn'}
const icon: Record<string, string> = {good: '●', warn: '▲', bad: '■'}
function Badge({value, label}: {value: string | null | undefined; label?: string}) {
  const kind = tone[value || ''] || ''
  return <span className={`mon-badge ${kind && 'mon-' + kind}`}><span aria-hidden="true">{icon[kind] || '○'}</span>{label ?? words(value)}</span>
}
function duration(seconds: number | null | undefined) {
  if (seconds == null) return 'Not measured'
  const d = Math.floor(seconds / 86400), h = Math.floor(seconds % 86400 / 3600), m = Math.floor(seconds % 3600 / 60)
  return d ? `${d} d ${h} h` : h ? `${h} h ${m} min` : `${m} min`
}
const speed = (bps: number | null) => bps == null ? 'Not reported' : bps >= 1e9 ? `${bps / 1e9} Gbps` : `${bps / 1e6} Mbps`
const yes = (value: unknown, on: string, off: string) => value === true ? on : value === false ? off : 'Not measured'
const Tile = ({label, children}: {label: string; children: ReactNode}) => <div><dt>{label}</dt><dd>{children}</dd></div>
const maintenance = (m: Maintenance) => m && <small>Planned work: {words(m.reason)} ({m.reference})</small>

function useLoad<T>(path: string | null, refresh: number) {
  const [state, setState] = useState<{data: T | null; error: string; loading: boolean}>({data: null, error: '', loading: true})
  useEffect(() => {
    if (!path) return
    const control = new AbortController()
    setState(old => ({...old, error: '', loading: true}))
    request(path, {signal: control.signal}).then(data => { if (!control.signal.aborted) setState({data, error: '', loading: false}) })
      .catch(e => { if (!control.signal.aborted) setState({data: null, error: (e as Error).message, loading: false}) })
    return () => control.abort()
  }, [path, refresh])
  return state
}
const Status = ({state, what}: {state: {data: unknown; error: string; loading: boolean}; what: string}) => state.error
  ? <p role="alert">{what} unavailable: {state.error}. Nothing is assumed healthy.</p> : state.loading && !state.data ? <p role="status">Loading {what.toLowerCase()}…</p> : null

function Devices({open, refresh}: {open: (id: number) => void; refresh: number}) {
  const [draft, setDraft] = useState(''), [q, setQ] = useState(''), [monitored, setMonitored] = useState(true), [offset, setOffset] = useState(0)
  const state = useLoad<{total: number; limit: number; items: Row[]}>(`/monitoring/standard/devices?${new URLSearchParams({q, monitored: String(monitored), offset: String(offset), limit: '25'})}`, refresh), data = state.data
  return <section aria-label="Monitored device inventory"><form className="mon-filters" onSubmit={e => { e.preventDefault(); setOffset(0); setQ(draft) }}>
    <label>Device or model<input value={draft} maxLength={100} onChange={e => setDraft(e.target.value)}/></label>
    <label>Show<select value={String(monitored)} onChange={e => { setMonitored(e.target.value === 'true'); setOffset(0) }}><option value="true">Devices with a collector</option><option value="false">All inventory devices</option></select></label><button>Search devices</button></form>
    <Status state={state} what="Device inventory"/>
    {data && <><p>{data.total} matching devices. Values are shown only while they are fresh.</p>{!data.items.length && <p>No device matches. Collectors are enrolled by an administrator on the NOC host.</p>}
      {data.items.length > 0 && <Table aria-label="Monitored devices" localControls={false}><thead><tr><th>Device</th><th>Reachability (ICMP)</th><th>Management reading</th><th>CPU / memory</th><th>Interfaces up</th><th>Alerts</th></tr></thead><tbody>{data.items.map(d => <tr key={d.id}>
        <td><button onClick={() => open(d.id)}>{d.name}</button><small>{[d.vendor, d.model, d.role].filter(Boolean).join(' · ') || 'Model not recorded'}</small>{maintenance(d.maintenance)}</td>
        <td>{d.reachability ? <Badge value={d.reachability}/> : <Badge value={d.reachability_freshness}/>}{d.reachability && <small>{measured(d.loss_percent, '% loss')} · {measured(d.latency_ms, ' ms')}</small>}</td>
        <td><Badge value={d.management_freshness === 'fresh' ? d.management : d.management_freshness}/>{d.management_freshness !== 'fresh' && d.management !== 'not_configured' && <small>{words(d.management)}</small>}<small>{d.collectors.map(c => c.kind).join(', ') || 'No collector'}</small></td>
        <td>{measured(d.cpu_percent, '%')} / {measured(d.memory_percent, '%')}<small>Uptime {duration(d.uptime_seconds)}</small></td>
        <td>{d.interfaces_total === null ? 'Not measured' : `${d.interfaces_up} of ${d.interfaces_total}`}</td>
        <td>{Object.entries(d.alerts).length ? Object.entries(d.alerts).map(([k, n]) => <Badge key={k} value={k} label={`${n} ${k}`}/>) : 'None active'}</td></tr>)}</tbody></Table>}
      <button disabled={!offset} onClick={() => setOffset(n => Math.max(0, n - 25))}>Previous devices</button><button disabled={offset + 25 >= data.total} onClick={() => setOffset(n => n + 25)}>Next devices</button></>}
  </section>
}

type Chart = {title: string; unit: string; lines: SeriesLine[]; max?: number}
const charts: Record<string, Chart[]> = {
  interface: [{title: 'Throughput', unit: 'Mbps', lines: [{key: 'rx_mbps', label: 'Received'}, {key: 'tx_mbps', label: 'Transmitted'}]}, {title: 'Utilization of reported speed', unit: '%', max: 100, lines: [{key: 'utilization_percent', label: 'Utilization'}]}, {title: 'Errors and discards', unit: 'per second', lines: [{key: 'errors_per_second', label: 'Errors'}, {key: 'discards_per_second', label: 'Discards'}]}],
  reachability: [{title: 'Round-trip latency', unit: 'ms', lines: [{key: 'latency_ms', label: 'Latency'}]}, {title: 'Packet loss', unit: '%', max: 100, lines: [{key: 'loss_percent', label: 'Loss'}]}],
  system: [{title: 'CPU and memory', unit: '%', max: 100, lines: [{key: 'cpu_percent', label: 'CPU'}, {key: 'memory_percent', label: 'Memory'}]}, {title: 'Equipment temperature', unit: '°C', lines: [{key: 'temperature_c', label: 'Temperature'}]}],
  environment: [{title: 'Cabinet temperature', unit: '°C', lines: [{key: 'cabinet_temperature_c', label: 'Cabinet'}]}, {title: 'Humidity', unit: '% RH', max: 100, lines: [{key: 'humidity_percent', label: 'Humidity'}]}],
  power: [{title: 'Battery charge and UPS load', unit: '%', max: 100, lines: [{key: 'battery_charge_percent', label: 'Battery charge'}, {key: 'ups_load_percent', label: 'UPS load'}]}, {title: 'Input and output voltage', unit: 'V AC', lines: [{key: 'input_voltage', label: 'Input'}, {key: 'output_voltage', label: 'Output'}]}, {title: 'DC supply voltage', unit: 'V DC', lines: [{key: 'dc_voltage', label: 'DC supply'}]}, {title: 'Reported battery runtime', unit: 'minutes', lines: [{key: 'reported_runtime_minutes', label: 'Runtime'}]}],
}

function HistoryView({id, detail, choice, setChoice, refresh}: {id: number; detail: Detail; choice: string; setChoice: (v: string) => void; refresh: number}) {
  const [hours, setHours] = useState('24')
  const managed = detail.sources.snmp ? 'snmp' : 'mikrotik', [series, source, ...rest] = choice.split('|'), key = rest.join('|')
  const query = new URLSearchParams({series, source: source || managed, hours, ...(key ? {interface: key} : {})})
  const state = useLoad<History>(`/monitoring/standard/devices/${id}/history?${query}`, refresh), data = state.data
  const shown = data ? charts[series].filter(c => c.lines.some(l => data.points.some(p => typeof p[l.key] === 'number'))) : []
  return <section aria-label="Measured history"><h4>History</h4><div className="mon-filters"><label>Range<select value={hours} onChange={e => setHours(e.target.value)}><option value="1">Last hour</option><option value="24">Last 24 hours</option><option value="168">Last 7 days</option></select></label>
    <label>Measurement<select value={choice} onChange={e => setChoice(e.target.value)}><option value="reachability|">Reachability</option><option value="system|">CPU, memory and temperature</option><option value="power|">Power and UPS</option><option value="environment|">Environment</option>{detail.interfaces.map(i => <option key={i.source + i.key} value={`interface|${i.source}|${i.key}`}>Interface {i.label}</option>)}</select></label></div>
    <Status state={state} what="History"/>
    {data && <div style={{opacity: state.loading ? .5 : 1}}>{shown.length ? <div className="mon-charts">{shown.map(c => <TimeSeries key={c.title} title={c.title} unit={c.unit} lines={c.lines} points={data.points} fixedMax={c.max}/>)}</div> : <p>No measured history for this selection and range.</p>}
      <p>{data.samples} stored readings{data.averaged && ', averaged for display'}{data.truncated && '; the oldest part of this range is not shown'}. {data.note}</p></div>}
  </section>
}

const upsState: Record<string, string> = {normal: 'On utility power', battery: 'Running on battery', bypass: 'Bypassed, load unprotected', none: 'No output', booster: 'Boosting low input', reducer: 'Reducing high input', other: 'Other'}
function Profile({id, close, refresh}: {id: number; close: () => void; refresh: number}) {
  const state = useLoad<Detail>(`/monitoring/standard/devices/${id}`, refresh), d = state.data, [choice, setChoice] = useState('reachability|')
  if (!d) return <section aria-label="Device health profile"><button onClick={close}>Back to devices</button><Status state={state} what="Device profile"/></section>
  const system = (d.sources.snmp || d.sources.mikrotik)?.system, ups = d.ups, legacy = d.sources.snmp?.system?.security === 'snmpv2c_legacy_cleartext'
  return <section aria-label="Device health profile"><button onClick={close}>Back to devices</button><h3>{d.name}</h3><p>{[d.vendor, d.model, d.firmware && `firmware ${d.firmware}`, d.role].filter(Boolean).join(' · ') || 'Model not recorded'} · site {d.site_name ?? 'not recorded'}</p>{maintenance(d.maintenance)}
    {legacy && <p className="mon-note" role="note"><strong>Unencrypted SNMPv2c.</strong> The community string and readings of this device cross the network in clear text under a separate, expiring authorization.</p>}
    <dl className="mon-tiles"><Tile label="Reachability">{d.reachability ? d.reachability.freshness === 'fresh' ? <Badge value={d.reachability.received ? 'responding' : 'not_responding'}/> : <Badge value={d.reachability.freshness}/> : 'Not configured'}</Tile>
      <Tile label="Packet loss">{measured(d.reachability?.loss_percent, '%')}</Tile><Tile label="Latency">{measured(d.reachability?.latency_avg_ms, ' ms')}</Tile>
      <Tile label="CPU">{measured(system?.cpu_percent, '%')}</Tile><Tile label="Memory">{measured(system?.memory_percent, '%')}</Tile><Tile label="Uptime">{duration(system?.uptime_seconds as number | undefined)}</Tile></dl>
    <p>{Object.entries(d.sources).map(([k, s]) => `${k}: ${s.freshness}, last reading ${stamp(s.observed_at)}`).join(' · ') || 'No reading recorded.'}</p>
    <h4>Interfaces</h4>{d.interfaces.length ? <Table aria-label="Interface monitoring"><thead><tr><th>Interface</th><th>State</th><th>Speed</th><th>Received</th><th>Transmitted</th><th>Utilization</th><th>Errors RX / TX per s</th><th>Discards RX / TX per s</th><th>History</th></tr></thead><tbody>{d.interfaces.map(i => <tr key={i.source + i.key}><td>{i.label}<small>{i.source} · {i.freshness}{i.changes_1h ? ` · state changes in 1 h: ${i.changes_1h}` : ''}</small></td>
      <td>{i.state !== 'ok' ? <Badge value="stale" label={words(i.state)}/> : i.admin === 'down' ? <Badge value={null} label="disabled by administrator"/> : <Badge value={i.oper}/>}</td><td>{speed(i.speed_bps)}</td>
      <td>{measured(i.rates.rx_mbps, ' Mbps')}{i.rate_state !== 'measured' && <small>{words(i.rate_state)}</small>}</td><td>{measured(i.rates.tx_mbps, ' Mbps')}</td><td>{measured(i.rates.utilization_percent, '%')}</td>
      <td>{measured(i.rates.rx_errors_per_second)} / {measured(i.rates.tx_errors_per_second)}</td><td>{measured(i.rates.rx_discards_per_second)} / {measured(i.rates.tx_discards_per_second)}</td>
      <td><button aria-label={`Show history of ${i.label}`} onClick={() => setChoice(`interface|${i.source}|${i.key}`)}>Graph</button></td></tr>)}</tbody></Table> : <p>No interface is enrolled for this device.</p>}
    <HistoryView id={id} detail={d} choice={choice} setChoice={setChoice} refresh={refresh}/>
    {ups && <section aria-label="UPS and power"><h4>UPS and power</h4><dl className="mon-tiles"><Tile label="Output source">{upsState[ups.output_source] ?? 'Not reported'}</Tile><Tile label="Battery">{ups.battery_status ? words(ups.battery_status) : 'Not reported'}</Tile><Tile label="Charge">{measured(ups.charge_percent, '%')}</Tile><Tile label="Runtime (UPS estimate)">{measured(ups.runtime_minutes, ' min')}</Tile><Tile label="Load">{measured(ups.load_percent, '%')}</Tile><Tile label="Input / output">{measured(ups.input_voltage, ' V')} / {measured(ups.output_voltage, ' V')}</Tile><Tile label="Utility power">{yes(ups.ac_present, 'Present', 'Lost')}</Tile></dl>
      {ups.transfers?.length > 0 && <><h5>Transfers in the last 24 hours</h5><ul>{ups.transfers.map((t: any, i: number) => <li key={i}>{stamp(new Date(t.at * 1000).toISOString())}: {words(t.from)} to {words(t.to)}</li>)}</ul></>}<p>Read-only. The NOC cannot test, shut down or restart a UPS.</p></section>}
    {!ups && Object.keys(d.power).length > 0 && <><h4>Power</h4><dl className="mon-tiles"><Tile label="DC supply">{measured(d.power.dc_voltage, ' V')}</Tile><Tile label="Power supplies">{yes(d.power.supply_ok, 'Working', 'Failure reported')}</Tile></dl></>}
    {d.sensors.length > 0 && <><h4>Environmental sensors</h4><Table aria-label="Environmental sensors"><thead><tr><th>Sensor</th><th>Measures</th><th>Reading</th></tr></thead><tbody>{d.sensors.map(s => <tr key={s.role}><td>{s.label}</td><td>{words(s.role)}</td><td>{s.state !== 'ok' ? <Badge value="stale" label={words(s.state)}/> : typeof s.value === 'boolean' ? s.value ? 'Yes' : 'No' : measured(s.value, {cabinet_temperature: ' °C', equipment_temperature: ' °C', humidity: '% RH', dc_voltage: ' V', battery_voltage: ' V'}[s.role] ?? '')}</td></tr>)}</tbody></Table></>}
    {d.routing.length > 0 && <><h4>Routing neighbors</h4><Neighbors rows={d.routing}/></>}
    <h4>Alerts on this device</h4>{d.alerts.length ? <ul>{d.alerts.map(a => <li key={a.id}><Badge value={a.state === 'active' ? a.severity : null} label={a.state === 'active' ? a.severity : words(a.state)}/> {words(a.rule)} on {a.series} since {stamp(a.first_seen_at)}{maintenance(a.maintenance)}</li>)}</ul> : <p>No open alert is recorded. That is not proof of health when readings are missing.</p>}
  </section>
}

function Neighbors({rows}: {rows: Routing[]}) {
  return <Table aria-label="Routing neighbors"><thead><tr>{rows[0]?.device_id && <th>Router</th>}<th>Protocol</th><th>Neighbor</th><th>State</th><th>Session age</th><th>Remote AS / prefixes</th><th>Changes in 24 h</th></tr></thead><tbody>{rows.map((r, i) => <tr key={i}>{r.device_id && <td>{r.device ?? `Device ${r.device_id}`}</td>}<td>{r.protocol.toUpperCase()}</td><td>{r.peer}</td>
    <td>{r.freshness === 'fresh' ? <Badge value={r.status} label={words(r.state)}/> : <Badge value={r.freshness}/>}{r.status !== 'up' && r.last_up_at && <small>Last up {stamp(new Date(r.last_up_at * 1000).toISOString())}</small>}</td><td>{duration(r.established_seconds)}</td><td>{r.remote_as ?? 'n/a'} / {r.prefixes ?? 'n/a'}</td><td>{r.changes_24h ?? r.changes?.length ?? 0}</td></tr>)}</tbody></Table>
}
function RoutingView({refresh}: {refresh: number}) {
  const state = useLoad<{items: Routing[]; has_more: boolean}>('/monitoring/standard/routing?limit=100', refresh)
  return <section aria-label="Routing neighbor views"><Status state={state} what="Routing neighbors"/>{state.data && (state.data.items.length ? <Neighbors rows={state.data.items}/> : <p>No BGP or OSPF neighbor has been read. RouterOS 7 sessions need the optional routing reads; other routers need enrolled neighbors.</p>)}{state.data?.has_more && <p>Showing the first 100 collectors.</p>}</section>
}

type Site = {id: number; name: string; type: string; devices: number; verified_active_services: number; state: string; classification: string | null; maintenance: Maintenance}
type Link = {id: number; name: string; type: string; a_site_id: number | null; z_site_id: number | null; state: string; classification: string | null; maintenance: Maintenance}
type Topology = {truncated: boolean; physical: {sites: Site[]; links: Link[]; note: string}; logical: {servers: {id: number; name: string; status: string; circuits: number | null; last_success_at: string | null}[]; note: string}; episodes: {id: number; key: string; parent_id: number | null; classification: string; confidence: string; started_at: string; incident_id: number | null}[]}
function TopologyView({refresh, incident}: {refresh: number; incident: (id: number) => void}) {
  const state = useLoad<Topology>('/monitoring/standard/topology', refresh), t = state.data
  if (!t) return <Status state={state} what="Topology"/>
  const roots = t.episodes.filter(e => !e.parent_id || !t.episodes.some(p => p.id === e.parent_id)), name = (id: number | null) => t.physical.sites.find(s => s.id === id)?.name ?? 'not recorded'
  const label = (key: string) => { const [kind, id] = key.split(':'); return kind === 'site' && t.physical.sites.some(s => s.id === Number(id)) ? name(Number(id)) : kind === 'link' ? t.physical.links.find(l => l.id === Number(id))?.name ?? key : key.replace(':', ' ') }
  const branch = (e: Topology['episodes'][number], seen: number[]): ReactNode => <li key={e.id}><Badge value="down" label={words(e.classification)}/> {label(e.key)} · {words(e.confidence)} · since {stamp(e.started_at)} {e.incident_id && <button onClick={() => incident(e.incident_id!)}>Open incident {e.incident_id}</button>}{!seen.includes(e.id) && t.episodes.some(c => c.parent_id === e.id) && <ul>{t.episodes.filter(c => c.parent_id === e.id).map(c => branch(c, [...seen, e.id]))}</ul>}</li>
  return <section aria-label="Infrastructure dependency topology"><h4>Current outages by probable cause</h4>{roots.length ? <ul className="mon-tree">{roots.map(e => branch(e, []))}</ul> : <p>No open outage episode. Sites without measurements are listed below as not measured.</p>}<p>Grouping under a cause is a recorded correlation. Each item keeps its own evidence and recovers on its own.</p>
    <h4>Physical network</h4><p>{t.physical.note}</p><Table aria-label="Physical sites"><thead><tr><th>Site</th><th>Type</th><th>Measured state</th><th>Devices</th><th>Verified active services</th></tr></thead><tbody>{t.physical.sites.map(s => <tr key={s.id}><td>{s.name}{maintenance(s.maintenance)}</td><td>{s.type}</td><td><Badge value={s.state}/>{s.classification && s.state !== 'up' && <small>{words(s.classification)}</small>}</td><td>{s.devices}</td><td>{s.verified_active_services}</td></tr>)}</tbody></Table>
    {t.physical.links.length > 0 && <Table aria-label="Physical links"><thead><tr><th>Link</th><th>Type</th><th>Between</th><th>Measured state</th></tr></thead><tbody>{t.physical.links.map(l => <tr key={l.id}><td>{l.name}{maintenance(l.maintenance)}</td><td>{l.type}</td><td>{name(l.a_site_id)} and {name(l.z_site_id)}</td><td><Badge value={l.state}/></td></tr>)}</tbody></Table>}
    <h4>Logical shaping (LibreQoS)</h4><p>{t.logical.note}</p>{t.logical.servers.length ? <ul>{t.logical.servers.map(s => <li key={s.id}>{s.name}: {words(s.status)} · {s.circuits ?? 'unknown number of'} circuits · last read {stamp(s.last_success_at)}</li>)}</ul> : <p>No LibreQoS server is configured.</p>}{t.truncated && <p>Showing the first 500 sites and 1,000 links.</p>}</section>
}

type Configuration = {scheduler_enabled: boolean; offline_mode: boolean; administrator_approved: boolean; standard_snmp_enabled: boolean; icmp_enabled: boolean; router_lanes: number; legacy_snmpv2c: {enabled: boolean; approved: boolean; observed_devices: number; warning: string}; collectors: Record<string, {enabled: number; failing: number}>; alert_policy: Record<string, number>; active_maintenance: {reference: string; target: Record<string, number>}[]; configured_through: string}
function ConfigurationView({refresh}: {refresh: number}) {
  const state = useLoad<Configuration>('/monitoring/standard/configuration', refresh), c = state.data
  if (!c) return <Status state={state} what="Monitoring configuration"/>
  const on = (v: boolean) => v ? 'Enabled' : 'Disabled'
  return <section aria-label="Monitoring configuration"><dl className="mon-tiles"><Tile label="Scheduler">{on(c.scheduler_enabled)}</Tile><Tile label="Offline mode">{on(c.offline_mode)}</Tile><Tile label="Administrator approval">{c.administrator_approved ? 'Recorded' : 'Not recorded'}</Tile><Tile label="Standard SNMP">{on(c.standard_snmp_enabled)}</Tile><Tile label="ICMP reachability">{on(c.icmp_enabled)}</Tile><Tile label="RouterOS reads at once">{c.router_lanes}</Tile></dl>
    <div className="mon-note" role="note"><strong>SNMPv2c security warning.</strong> {c.legacy_snmpv2c.warning}<br/>Host setting: {on(c.legacy_snmpv2c.enabled)} · separate approval: {c.legacy_snmpv2c.approved ? 'recorded' : 'not recorded'} · devices using it in the last day: {c.legacy_snmpv2c.observed_devices}</div>
    <h4>Collectors</h4>{Object.keys(c.collectors).length ? <Table aria-label="Collectors by kind"><thead><tr><th>Kind</th><th>Enabled</th><th>Failing now</th></tr></thead><tbody>{Object.entries(c.collectors).map(([k, v]) => <tr key={k}><td>{words(k)}</td><td>{v.enabled}</td><td>{v.failing}</td></tr>)}</tbody></Table> : <p>No collector is enrolled.</p>}
    <h4>Active maintenance</h4>{c.active_maintenance.length ? <ul>{c.active_maintenance.map((m, i) => <li key={i}>{m.reference}: {Object.entries(m.target).filter(([, v]) => v).map(([k, v]) => `${words(k.replace(/_id$/, ''))} ${v}`).join(', ')}</li>)}</ul> : <p>No maintenance is active.</p>}<p>During maintenance, readings and alerts are still recorded; only their notifications are held.</p>
    <details><summary>Alert thresholds and hysteresis</summary><Table aria-label="Alert thresholds"><thead><tr><th>Setting</th><th>Value</th></tr></thead><tbody>{Object.entries(c.alert_policy).map(([k, v]) => <tr key={k}><td>{words(k)}</td><td>{String(v)}</td></tr>)}</tbody></Table></details><p>{c.configured_through}</p></section>
}

const views = ['devices', 'routing', 'topology', 'configuration'] as const
export default function NetworkMonitoring({onIncident}: {onIncident: (id: number) => void}) {
  const [view, setView] = useState<typeof views[number]>('devices'), [device, setDevice] = useState<number | null>(null), [refresh, setRefresh] = useState(0)
  return <article className="mon" aria-label="Network monitoring"><h3>Network monitoring</h3><p>Stored readings from enrolled collectors. This page sends nothing to equipment.</p>
    <div className="mon-tabs" role="group" aria-label="Network monitoring views">{views.map(v => <button key={v} aria-pressed={view === v} onClick={() => { setView(v); setDevice(null) }}>{v}</button>)}<button onClick={() => setRefresh(n => n + 1)}>Refresh readings</button></div>
    {view === 'devices' && (device ? <Profile key={device} id={device} close={() => setDevice(null)} refresh={refresh}/> : <Devices open={setDevice} refresh={refresh}/>)}
    {view === 'routing' && <RoutingView refresh={refresh}/>}{view === 'topology' && <TopologyView refresh={refresh} incident={onIncident}/>}{view === 'configuration' && <ConfigurationView refresh={refresh}/>}</article>
}

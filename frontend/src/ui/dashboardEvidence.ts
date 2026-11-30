// Pure projections of existing authorized responses; never infer missing measurements.
export function checkedState(device:any, now=Date.now()) {
  if (!device.monitor_enabled) return 'disabled'
  const at=Date.parse(device.monitor_last_checked_at||'')
  if (!Number.isFinite(at)||at>now+60_000||at<now-900_000) return 'unverified'
  return device.monitor_status==='up'?'up':device.monitor_status==='down'?'down':'unverified'
}
export function siteId(device:any) { return device.wisp_site_id??null }
export function formatAt(value?:string|null) { const at=Date.parse(value||'');return Number.isFinite(at)?new Date(at).toLocaleString():'Unavailable' }
export function finite(value:unknown) { return typeof value==='number'&&Number.isFinite(value)?value:null }
export function elapsed(value?:string|null) { const at=Date.parse(value||'');if(!Number.isFinite(at)||at>Date.now())return 'Unknown duration';const minutes=Math.floor((Date.now()-at)/60_000);return minutes<60?`${minutes}m`:`${Math.floor(minutes/60)}h ${minutes%60}m` }

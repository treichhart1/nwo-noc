// Pure projections of existing authorized responses; never infer missing measurements.
// The API names the check that answers for a device: TCP, or ICMP when no TCP check exists.
export function isChecked(device:any){return !!(device.checked_by||device.monitor_enabled)}
export function checkedAt(device:any):string|null{return (device.checked_by?device.checked_at:device.monitor_last_checked_at)||null}
export function checkedState(device:any, now=Date.now()) {
  if (!isChecked(device)) return 'disabled'
  const at=Date.parse(checkedAt(device)||''),state=device.checked_by?device.checked_state:device.monitor_status
  if (!Number.isFinite(at)||at>now+60_000||at<now-900_000) return 'unverified'
  return state==='up'?'up':state==='down'?'down':'unverified'
}
export function siteId(device:any) { return device.wisp_site_id??null }
export function formatAt(value?:string|null) { const at=Date.parse(value||'');return Number.isFinite(at)?new Date(at).toLocaleString():'Unavailable' }
export function finite(value:unknown) { return typeof value==='number'&&Number.isFinite(value)?value:null }
export function elapsed(value?:string|null) { const at=Date.parse(value||'');if(!Number.isFinite(at)||at>Date.now())return 'Unknown duration';const minutes=Math.floor((Date.now()-at)/60_000);return minutes<60?`${minutes}m`:`${Math.floor(minutes/60)}h ${minutes%60}m` }
export function siteEvidenceState(site:any, devices:any[], now=Date.now()) {
  const inventory=devices.filter(d=>siteId(d)===site.id)
  if(inventory.some(d=>checkedState(d,now)==='down')) return 'down'
  // A bounded device response cannot establish complete site health. Unknown
  // expected inventory or any unmonitored/stale record must remain unverified.
  const expected=finite(site.device_count)
  return expected!==null&&expected>0&&inventory.length===expected&&inventory.every(d=>checkedState(d,now)==='up')?'up':'unknown'
}

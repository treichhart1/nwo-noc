// The approved dashboard reads one reachability result per device. The API names the check that
// answers: TCP, or ICMP when no TCP check exists. Give the dashboard that result unchanged.
export function checkedDevices(devices:any[]){
  return devices.map(d=>d.checked_by==='icmp'?{...d,monitor_enabled:true,monitor_status:d.checked_state,monitor_last_checked_at:d.checked_at}:d)
}

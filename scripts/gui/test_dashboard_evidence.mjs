import {test} from 'node:test'
import assert from 'node:assert/strict'
import {checkedState,finite,formatAt,siteId,siteEvidenceState} from '../../frontend/src/ui/dashboardEvidence.ts'
import {checkedDevices} from '../../frontend/src/ui/checkedDevices.ts'
const now=Date.parse('2026-11-30T00:00:00Z')
const device=(status,at,enabled=true)=>({monitor_status:status,monitor_last_checked_at:at,monitor_enabled:enabled})
test('stale, missing, future and unknown telemetry cannot establish health',()=>{
 assert.equal(checkedState(device('up','2026-11-29T23:59:00Z'),now),'up')
 assert.equal(checkedState(device('down','2026-11-29T23:59:00Z'),now),'down')
 for(const at of [null,'not-a-date','2026-11-29T23:44:59Z','2026-11-30T00:02:00Z'])assert.equal(checkedState(device('up',at),now),'unverified')
 assert.equal(checkedState(device('unknown','2026-11-29T23:59:00Z'),now),'unverified')
 assert.equal(checkedState(device('up','2026-11-29T23:59:00Z',false),now),'disabled')
})
test('only canonical site association and finite observed values are projected',()=>{
 assert.equal(siteId({wisp_site_id:17,site_id:99}),17)
 assert.equal(siteId({site_id:99}),null)
 assert.equal(finite(0),0)
 for(const value of [null,undefined,'0',NaN,Infinity])assert.equal(finite(value),null)
 assert.equal(formatAt('unparseable'),'Unavailable')
})

test('partial inventory and unmonitored records never produce healthy site coloring',()=>{
 const site={id:1,device_count:2},up={...device('up','2026-11-29T23:59:00Z'),wisp_site_id:1}
 assert.equal(siteEvidenceState(site,[up],now),'unknown')
 assert.equal(siteEvidenceState(site,[up,{...up,id:2}],now),'up')
 assert.equal(siteEvidenceState(site,[up,{...up,monitor_enabled:false}],now),'unknown')
 assert.equal(siteEvidenceState({id:1},[up],now),'unknown')
 assert.equal(siteEvidenceState(site,[{...up,monitor_status:'down'}],now),'down')
})

test('an ICMP check answers only for devices without a TCP check',()=>{
 const at='2026-11-29T23:59:00Z',icmp=state=>({...device('unknown',null,false),checked_by:'icmp',checked_state:state,checked_at:at})
 const tcp={...device('down',at),checked_by:'tcp',checked_state:'down',checked_at:at},none={...device('unknown',null,false),checked_by:null}
 assert.deepEqual(checkedDevices([icmp('up'),icmp('down'),icmp('unknown'),tcp,none]).map(d=>checkedState(d,now)),['up','down','unverified','down','disabled'])
 assert.equal(checkedState(checkedDevices([{...icmp('up'),checked_at:'2026-11-29T23:00:00Z'}])[0],now),'unverified')
})

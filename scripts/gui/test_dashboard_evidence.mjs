import {test} from 'node:test'
import assert from 'node:assert/strict'
import {checkedState,finite,formatAt,siteId} from '../../frontend/src/ui/dashboardEvidence.ts'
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

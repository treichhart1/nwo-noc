import {test,expect} from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'
test.skip(process.env.NOC_GUI_PREVIEW!=='true','Actual disposable synthetic PostgreSQL application required')

test('device actions explain rejected checks and validation without false outages or lost inputs',async({page})=>{
  const state=process.env.NOC_ACCEPTANCE_STATE!
  const env=Object.fromEntries(fs.readFileSync(path.join(state,'acceptance.env'),'utf8').trim().split('\n').map(l=>{const at=l.indexOf('=');return[l.slice(0,at),l.slice(at+1)]}))
  const fixture=JSON.parse(fs.readFileSync(path.join(state,'gui-fixture.json'),'utf8'))
  const errors:string[]=[];page.on('pageerror',e=>errors.push(e.name))
  await page.route('**/*',r=>new URL(r.request().url()).origin==='http://127.0.0.1:18090'?r.continue():r.abort())
  await page.goto('/?workspace=devices')
  await page.getByLabel('Username',{exact:true}).fill('acceptance')
  await page.getByLabel('Password',{exact:true}).fill(env.ADMIN_PASSWORD)
  await page.getByRole('button',{name:'Sign in',exact:true}).click()
  await expect(page.locator('h1')).toHaveText('Devices')
  const token=await page.evaluate(()=>localStorage.getItem('nwo_token'))
  const headers={Authorization:`Bearer ${token}`}
  const id=fixture.cellular_device_id
  const read=async()=>{const r=await page.request.get('/api/devices/'+id,{headers});expect(r.ok()).toBe(true);return r.json()}
  const original=await read()
  expect(original.cpu).toBe(0);expect(original.ram).toBe(0)
  const inventory=page.getByRole('region',{name:'Device inventory',exact:true})
  const open=async()=>{await inventory.getByLabel('Search devices',{exact:true}).fill(original.name);await inventory.getByRole('button',{name:original.name,exact:true}).click();await expect(page.locator('.drawer')).toBeVisible()}
  const drawer=page.locator('.drawer')
  const patch=async(data:any)=>{const r=await page.request.patch('/api/devices/'+id,{headers,data});expect(r.ok()).toBe(true)}
  try{
    await open();await expect(drawer.locator('dl').getByText('0%',{exact:true})).toHaveCount(2)
    await drawer.getByLabel('TCP port',{exact:true}).fill('99999')
    await drawer.getByRole('button',{name:'Save WISP assignment',exact:true}).click()
    await expect(drawer.getByRole('alert')).toContainText('monitor_port')
    await expect(drawer.getByLabel('TCP port',{exact:true})).toHaveValue('99999')
    await expect(drawer.getByRole('alert')).not.toContainText('[object Object]')
    await drawer.getByLabel('TCP port',{exact:true}).fill('443')
    await drawer.getByLabel('Monitor host',{exact:true}).fill('192.0.2.142')
    await drawer.getByRole('button',{name:'Save WISP assignment',exact:true}).click()
    await expect(drawer).toHaveCount(0)
    const before=await read()
    const history=await page.request.get('/api/devices/'+id+'/monitor/checks',{headers});expect(history.ok()).toBe(true)
    const count=(await history.json()).length
    await open();await drawer.getByRole('button',{name:'Run check now',exact:true}).click()
    await expect(drawer.getByRole('alert')).toContainText('offline policy; no network observation')
    await expect(drawer.getByRole('button',{name:'Run check now',exact:true})).toBeEnabled()
    const after=await read()
    for(const key of ['monitor_status','monitor_last_checked_at','monitor_consecutive_failures'])expect(after[key]).toEqual(before[key])
    const following=await page.request.get('/api/devices/'+id+'/monitor/checks',{headers});expect(following.ok()).toBe(true);expect((await following.json()).length).toBe(count)
    expect(errors).toEqual([])
  }finally{
    await patch({monitor_host:original.monitor_host,monitor_port:original.monitor_port})
  }
})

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

test('independent UISP forms retain source identity and write-only encrypted credentials without host activation',async({page})=>{
  const state=process.env.NOC_ACCEPTANCE_STATE!
  const env=Object.fromEntries(fs.readFileSync(path.join(state,'acceptance.env'),'utf8').trim().split('\n').map(l=>{const at=l.indexOf('=');return[l.slice(0,at),l.slice(at+1)]}))
  const errors:string[]=[];page.on('pageerror',e=>errors.push(e.name))
  await page.route('**/*',r=>new URL(r.request().url()).origin==='http://127.0.0.1:18090'?r.continue():r.abort())
  await page.goto('/?workspace=settings');await page.getByLabel('Username',{exact:true}).fill('acceptance');await page.getByLabel('Password',{exact:true}).fill(env.ADMIN_PASSWORD);await page.getByRole('button',{name:'Sign in',exact:true}).click()
  const panel=page.getByRole('region',{name:'Independent UISP servers',exact:true})
  await expect(panel).toBeVisible();await panel.locator('summary').click()
  const tokens=['synthetic-gui142-east-canary','synthetic-gui142-west-canary']
  for(const [index,id] of ['gui142-east','gui142-west'].entries()){
    await panel.getByLabel('Selected UISP server',{exact:true}).selectOption('')
    await panel.getByLabel('Stable UISP server ID',{exact:true}).fill(id)
    await panel.getByLabel('UISP server label',{exact:true}).fill('Synthetic '+id)
    await panel.getByLabel('Approved UISP HTTPS origin',{exact:true}).fill(`https://${id}.example.invalid`)
    await panel.getByLabel('Request this source enabled after separate authorization',{exact:true}).check()
    await panel.getByRole('button',{name:'Save UISP source configuration',exact:true}).click()
    await expect(panel.getByLabel('Selected UISP server',{exact:true})).toHaveValue(id)
    await panel.getByLabel('Write-only UISP read-only token',{exact:true}).fill(tokens[index])
    await panel.getByRole('button',{name:'Store encrypted UISP token',exact:true}).click()
    await expect(panel.getByText('Encrypted UISP token stored; prior source authorization revoked.',{exact:true})).toBeVisible()
    await expect(panel.getByLabel('Write-only UISP read-only token',{exact:true})).toHaveValue('')
    await expect(panel.getByRole('button',{name:'Authorize exact UISP source',exact:true})).toBeDisabled()
    await expect(panel.getByRole('button',{name:'Collect approved UISP source',exact:true})).toBeDisabled()
  }
  const token=await page.evaluate(()=>localStorage.getItem('nwo_token'))
  const r=await page.request.get('/api/integrations/uisp/servers',{headers:{Authorization:`Bearer ${token}`}});expect(r.ok()).toBe(true)
  const data=await r.json();for(const secret of tokens)expect(JSON.stringify(data)).not.toContain(secret)
  for(const id of ['gui142-east','gui142-west']){const row=data.find((v:any)=>v.id===id);expect(row.source).toBe('uisp:'+id);expect(row.credential_configured).toBe(true);expect(row.authorized).toBe(false);expect(row.host_enabled).toBe(false)}
  const output=process.env.NOC142_GUI_OUTPUT;if(output)fs.mkdirSync(output,{recursive:true,mode:0o700})
  for(const theme of ['dark','light']){
    const toggle=page.getByRole('button',{name:theme==='dark'?'Switch to dark theme':'Switch to light theme',exact:true});if(await toggle.count())await toggle.click()
    for(const width of [1920,390]){await page.setViewportSize({width,height:width===390?844:1080});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);if(output)await page.screenshot({path:path.join(output,`uisp-${theme}-${width}.png`),fullPage:true})}
  }
  await panel.getByLabel('Selected UISP server',{exact:true}).selectOption('gui142-east')
  await panel.getByRole('button',{name:'Disable and revoke UISP source',exact:true}).click()
  await expect(panel.getByText('UISP source disabled and authorization revoked; history and encrypted credentials retained.',{exact:true})).toBeVisible()
  expect(errors).toEqual([])
  if(output)fs.writeFileSync(path.join(output,'result.json'),JSON.stringify({actual_application:true,synthetic_only:true,encrypted_write_only_configuration:true,host_activation_disabled:true,source_identity_preserved:true,themes:['dark','light'],widths:[1920,390],uncaught_errors:errors},null,2))
})

test('tower inventory does not claim healthy availability for an empty inventory',async({page})=>{
  const env=Object.fromEntries(fs.readFileSync(path.join(process.env.NOC_ACCEPTANCE_STATE!,'acceptance.env'),'utf8').trim().split('\n').map(l=>{const i=l.indexOf('=');return[l.slice(0,i),l.slice(i+1)]}))
  await page.route('**/*',r=>new URL(r.request().url()).origin==='http://127.0.0.1:18090'?r.continue():r.abort())
  await page.goto('/?workspace=sites');await page.getByLabel('Username',{exact:true}).fill('acceptance');await page.getByLabel('Password',{exact:true}).fill(env.ADMIN_PASSWORD);await page.getByRole('button',{name:'Sign in',exact:true}).click()
  await expect(page.locator('h1')).toHaveText('Towers & POPs')
  const token=await page.evaluate(()=>localStorage.getItem('nwo_token'));const headers={Authorization:`Bearer ${token}`}
  const name='Synthetic NOC142 unmeasured tower'
  const created=await page.request.post('/api/sites',{headers,data:{name}});expect(created.status()).toBe(201);const site=await created.json()
  try{
    await page.reload();await expect(page.locator('h1')).toHaveText('Towers & POPs')
    await page.getByLabel('Search towers and POPs',{exact:true}).fill(name)
    const card=page.locator('.siteCard').filter({hasText:name});await expect(card).toHaveCount(1)
    await expect(card.getByText('Unmeasured',{exact:true})).toBeVisible();await expect(card).not.toContainText('100%')
    await expect(card.locator('strong[title]')).toHaveAttribute('title','Recorded inventory states do not establish current service availability')
    const unchanged=await page.request.get('/api/sites/'+site.id,{headers});expect((await unchanged.json()).device_count).toBe(0)
  }finally{expect((await page.request.delete('/api/sites/'+site.id,{headers})).status()).toBe(204)}
})

test('operator forms preserve rejected input, keyboard focus and a single pending submission',async({page})=>{
 const env=Object.fromEntries(fs.readFileSync(path.join(process.env.NOC_ACCEPTANCE_STATE!,'acceptance.env'),'utf8').trim().split('\n').map(l=>{const i=l.indexOf('=');return[l.slice(0,i),l.slice(i+1)]}))
 const errors:string[]=[];page.on('pageerror',e=>errors.push(e.name))
 await page.route('**/*',r=>new URL(r.request().url()).origin==='http://127.0.0.1:18090'?r.continue():r.abort())
 await page.goto('/?workspace=sites');await page.getByLabel('Username',{exact:true}).fill('acceptance');await page.getByLabel('Password',{exact:true}).fill(env.ADMIN_PASSWORD);await page.getByRole('button',{name:'Sign in',exact:true}).click();await expect(page.locator('h1')).toHaveText('Towers & POPs')
 const token=await page.evaluate(()=>localStorage.getItem('nwo_token'));const headers={Authorization:`Bearer ${token}`}
 const names=['Synthetic NOC142 duplicate modal','Synthetic NOC142 saved modal'];const ids:number[]=[]
 const created=await page.request.post('/api/sites',{headers,data:{name:names[0]}});expect(created.status()).toBe(201);ids.push((await created.json()).id)
 const add=page.getByRole('button',{name:'Add site',exact:true}),dialog=page.getByRole('dialog',{name:'Add WISP site',exact:true})
 let release=()=>{};let submitted=0
 try{
  await add.click();await expect(dialog.getByLabel('Site name',{exact:true})).toBeFocused()
  await dialog.getByLabel('Site name',{exact:true}).fill(names[0]);await dialog.getByRole('button',{name:'Save',exact:true}).click()
  await expect(dialog.getByRole('alert')).toContainText('site with this name already exists');await expect(dialog.getByLabel('Site name',{exact:true})).toHaveValue(names[0])
  await dialog.getByRole('button',{name:'Save',exact:true}).focus();await page.keyboard.press('Tab');await expect(dialog.getByRole('button',{name:'Close Add WISP site',exact:true})).toBeFocused()
  await page.keyboard.press('Escape');await expect(dialog).toHaveCount(0);await expect(add).toBeFocused()
  await add.click();await dialog.getByLabel('Site name',{exact:true}).fill(names[1])
  const gate=new Promise<void>(resolve=>{release=resolve})
  await page.route('**/api/sites',async r=>{if(r.request().method()==='POST'&&r.request().postDataJSON()?.name===names[1]){submitted++;await gate}await r.continue()})
  await dialog.getByRole('button',{name:'Save',exact:true}).click();await expect(dialog.getByRole('button',{name:'Saving…',exact:true})).toBeDisabled()
  await expect(dialog.getByRole('button',{name:'Cancel',exact:true})).toBeDisabled();await expect(dialog.getByLabel('Site name',{exact:true})).toBeDisabled()
  await page.keyboard.press('Escape');await expect(dialog).toBeVisible();await expect.poll(()=>submitted).toBe(1)
  release();await expect(dialog).toHaveCount(0)
  const list=await page.request.get('/api/sites',{headers});expect(list.ok()).toBe(true);const matches=(await list.json()).filter((s:any)=>s.name===names[1]);expect(matches).toHaveLength(1);ids.push(matches[0].id);expect(errors).toEqual([])
 }finally{release();for(const id of ids)expect((await page.request.delete('/api/sites/'+id,{headers})).status()).toBe(204)}
})

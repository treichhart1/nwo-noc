import {test,expect} from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'
import {capture} from './gui-capture'
test.skip(process.env.NOC_GUI_PREVIEW!=='true','Requires actual isolated synthetic PostgreSQL-backed application')
const profiles=[{name:'desktop',width:1920,height:1080},{name:'qhd',width:2560,height:1440},{name:'tablet',width:1024,height:768},{name:'mobile',width:390,height:844}]

test('enterprise dashboard actual source evidence, filters, display modes and keyboard contracts',async({browser})=>{
 test.setTimeout(240000)
 const state=process.env.NOC_ACCEPTANCE_STATE!
 const env=Object.fromEntries(fs.readFileSync(path.join(state,'acceptance.env'),'utf8').trim().split('\n').map(l=>{const at=l.indexOf('=');return [l.slice(0,at),l.slice(at+1)]}))
 const evidence:any[]=[]
 for(const viewport of profiles){
  const context=await browser.newContext({viewport,deviceScaleFactor:1})
  await context.addInitScript(()=>{if(localStorage.getItem('noc.ui.theme')===null)localStorage.setItem('noc.ui.theme',JSON.stringify('dark'));localStorage.setItem('noc.ui.compact','false')})
  await context.route('**/*',async route=>{const origin=new URL(route.request().url()).origin;if(origin==='http://127.0.0.1:18090')await route.continue();else await route.abort()})
  const page=await context.newPage(),errors:string[]=[];page.on('pageerror',e=>errors.push(e.message))
  await page.goto('/');await expect(page.getByLabel('Password',{exact:true})).toHaveAttribute('type','password')
  await capture(page,61,'NOC-137A · administrator login',viewport)
  await page.getByLabel('Username',{exact:true}).fill('acceptance');await page.getByLabel('Password',{exact:true}).fill(env.ADMIN_PASSWORD);await page.getByRole('button',{name:'Sign in',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Network topology',exact:true})).toBeVisible()
  const workspace=page.locator('.noc-workspace');await expect(workspace).toHaveAttribute('data-ui-theme','dark')
  const token=await page.evaluate(()=>localStorage.getItem('nwo_token'))
  const get=async(url:string)=>{const response=await page.request.get('/api'+url,{headers:{Authorization:`Bearer ${token}`}});expect(response.ok()).toBe(true);return response.json()}
  const summary=await get('/monitoring/summary'),devices=await get('/devices'),sites=await get('/sites')
  await expect(page.locator('.noc-metric').first().locator('.noc-metric-value')).toHaveText(String(summary.fresh_up_devices))
  await expect(page.getByText('No measured bandwidth feed in this response',{exact:true})).toBeVisible()
  await expect(page.getByText('No verified loss measurement',{exact:true})).toBeVisible()
  await capture(page,62,'NOC-137A · expanded dark dashboard',viewport)
  await page.getByRole('button',{name:'Switch to light theme'}).click();await expect(workspace).toHaveAttribute('data-ui-theme','light')
  await capture(page,63,'NOC-137A · light dashboard',viewport)
  await page.reload();await expect(workspace).toHaveAttribute('data-ui-theme','light')
  await page.getByRole('button',{name:'Switch to dark theme'}).click()
  if(viewport.width>=1920){
   await page.getByRole('button',{name:'Collapse sidebar'}).click();await expect(workspace).toHaveClass(/noc-compact/)
   await capture(page,64,'NOC-137A · collapsed navigation',viewport)
   await page.getByRole('button',{name:'Expand sidebar'}).click()
   for(const group of ['Overview','Network Operations','Wireless and RF','Infrastructure and GIS','Customers','Business Intelligence','FCC Compliance','Communications','Administration'])await expect(page.getByRole('button',{name:group,exact:true})).toBeVisible()
   await page.getByRole('button',{name:'Enter full-screen NOC mode'}).click();await expect(workspace).toHaveClass(/noc-display-mode/)
   await expect(page.locator('.noc-sidebar')).toBeHidden();await expect(page.getByRole('button',{name:'Exit full-screen NOC mode'})).toBeVisible()
   await capture(page,65,'NOC-137A · full-screen NOC display',viewport)
   await page.locator('.noc-metric').first().click();await expect(page.locator('h1')).toHaveText('Devices')
   await expect(page.getByRole('button',{name:'Exit full-screen NOC mode'})).toBeVisible()
   await page.getByRole('button',{name:'Exit full-screen NOC mode'}).click();await expect(workspace).not.toHaveClass(/noc-display-mode/)
   await page.getByRole('button',{name:'Dashboard',exact:true}).click();await expect(page.locator('h1')).toHaveText('Dashboard')
  }else{
   if(viewport.name==='mobile')await page.getByRole('button',{name:'Open navigation',exact:true}).click()
   else await page.getByRole('button',{name:'Collapse sidebar'}).click()
   await capture(page,66,'NOC-137A · responsive navigation',viewport)
   if(viewport.name==='mobile')await page.keyboard.press('Escape');else await page.getByRole('button',{name:'Expand sidebar'}).click()
  }
  const site=sites.find((s:any)=>devices.some((d:any)=>d.wisp_site_id===s.id&&d.monitor_enabled))
  expect(site).toBeTruthy();await page.getByLabel('Site / POP',{exact:true}).selectOption(String(site.id))
  const selected=devices.filter((d:any)=>d.wisp_site_id===site.id&&d.monitor_enabled)
  await expect(page.locator('.noc-scope-note')).toContainText('Filtered loaded evidence')
  const counts=selected.filter((d:any)=>d.monitor_status==='up'&&Date.parse(d.monitor_last_checked_at)>=Date.now()-900000&&Date.parse(d.monitor_last_checked_at)<=Date.now()+60000).length
  await expect(page.locator('.noc-metric').first().locator('.noc-metric-value')).toHaveText(String(counts))
  await page.getByLabel('Device filter',{exact:true}).fill('no-such-synthetic-device-137a')
  await expect(page.locator('.noc-metric').first().locator('.noc-metric-value')).toHaveText('0')
  await page.getByRole('button',{name:'Clear filters',exact:true}).click()
  await page.getByLabel('Event window',{exact:true}).selectOption('1');await expect(page.getByLabel('Event window',{exact:true})).toHaveValue('1')
  const graph=page.getByRole('group',{name:'Interactive documented topology',exact:true})
  const node=graph.getByRole('button').first();await node.focus();await page.keyboard.press('Enter');await expect(node).toHaveAttribute('aria-pressed','true')
  await page.getByRole('button',{name:'Search authorized resources'}).click();await expect(page.getByLabel('Search devices, towers and navigation')).toBeFocused();await page.keyboard.press('Escape');await expect(page.getByRole('button',{name:'Search authorized resources'})).toBeFocused()
  const layout=await page.evaluate(()=>({width:innerWidth,height:innerHeight,documentWidth:document.documentElement.scrollWidth,main:document.querySelectorAll('main').length,h1:document.querySelectorAll('h1').length}))
  expect(layout.documentWidth).toBeLessThanOrEqual(viewport.width);expect(layout.main).toBe(1);expect(layout.h1).toBe(1);expect(errors).toEqual([])
  evidence.push({viewport,layout,page_errors:errors,source:'Actual API/database contracts, no response substitution'})
  await context.close()
 }
 // Compile and serve the exact baseline frontend against the same isolated backend.
 // This is the original application build, never replacement HTML or screenshot injection.
 const before=process.env.NOC137A_BEFORE_URL
 if(!before)throw new Error('Exact baseline application server required for before screenshots')
 const context=await browser.newContext({viewport:{width:1920,height:1080},deviceScaleFactor:1}),page=await context.newPage()
 await context.route('**/*',async r=>{if(new URL(r.request().url()).origin===before)await r.continue();else await r.abort()})
 const identity=await page.request.get(before+'/noc137a-source.json');expect(identity.ok()).toBe(true)
 expect((await identity.json()).source_commit).toBe('46604e1d4ed4fb71009d2baeb4ec3376dd294683')
 await page.goto(before);await expect(page.getByRole('heading',{name:'NWO NOC',exact:true})).toBeVisible()
 await expect(page.getByLabel('Username',{exact:true})).toBeVisible()
 await capture(page,71,'Before · PR139 baseline login · 46604e1',profiles[0])
 await page.getByLabel('Username',{exact:true}).fill('acceptance');await page.getByLabel('Password',{exact:true}).fill(env.ADMIN_PASSWORD);await page.getByRole('button',{name:'Sign in',exact:true}).click()
 await expect(page.getByRole('heading',{name:'Dashboard',exact:true})).toBeVisible()
 await capture(page,72,'Before · PR139 baseline dashboard · 46604e1',profiles[0]);await context.close()
 fs.writeFileSync(path.join(process.env.NOC_GUI_OUTPUT!,'enterprise-runtime.json'),JSON.stringify({page_errors:[],evidence,baseline_commit:'46604e1d4ed4fb71009d2baeb4ec3376dd294683',scope:'Shell/dashboard only; actual synthetic application; visual approval pending'},null,2))
})

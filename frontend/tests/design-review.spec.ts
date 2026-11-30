import {test,expect} from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'
import {capture,viewports} from './gui-capture'
test.skip(process.env.NOC_GUI_PREVIEW!=='true','Requires the actual isolated seeded application')

test('stage-one design review: real login, shell and dashboard in both themes',async({browser})=>{
 test.setTimeout(180000)
 const state=process.env.NOC_ACCEPTANCE_STATE!
 const env=Object.fromEntries(fs.readFileSync(path.join(state,'acceptance.env'),'utf8').trim().split('\n').map(l=>{const i=l.indexOf('=');return[l.slice(0,i),l.slice(i+1)]}))
 const evidence:{viewport:string,theme:string,width:number,documentWidth:number}[]=[]
 for(const viewport of viewports)for(const theme of ['dark','light']){
  const context=await browser.newContext({viewport,deviceScaleFactor:1})
  const page=await context.newPage(),errors:string[]=[]
  page.on('pageerror',e=>errors.push(e.message))
  await context.addInitScript(t=>{if(localStorage.getItem('noc.ui.theme')===null)localStorage.setItem('noc.ui.theme',JSON.stringify(t))},theme)
  await page.route('**/*',async r=>{if(new URL(r.request().url()).origin==='http://127.0.0.1:18090')await r.continue();else await r.abort()})
  await page.goto('/');await expect(page.getByLabel('Password',{exact:true})).toHaveAttribute('autocomplete','current-password')
  await capture(page,theme==='dark'?51:53,'Administrator login · '+theme,viewport)
  await page.getByLabel('Username',{exact:true}).fill('acceptance');await page.getByLabel('Password',{exact:true}).fill(env.ADMIN_PASSWORD)
  await page.getByRole('button',{name:'Sign in',exact:true}).click()
  const workspace=page.locator('.noc-workspace');await expect(workspace).toHaveAttribute('data-ui-theme',theme)
  await expect(page.getByRole('heading',{name:'Monitoring attention',exact:true})).toBeVisible()
  await expect(page.getByRole('region',{name:'Operational readiness'})).toContainText('Last successful check:')
  await expect(page.getByText('No measured bandwidth feed in this response',{exact:true})).toBeVisible()
  const token=await page.evaluate(()=>localStorage.getItem('nwo_token'))
  const monitoring=await page.request.get('/api/monitoring/summary',{headers:{Authorization:`Bearer ${token}`}})
  expect(monitoring.ok()).toBe(true)
  const data=await monitoring.json()
  await expect(page.locator('.noc-metric').first().locator('.noc-metric-value')).toHaveText(String(data.fresh_up_devices))
  // Truncate to a tenth: a partially down network must never round up to 100%.
  await expect(page.locator('.noc-health-donut b')).toHaveText(data.enabled_devices?String(Math.floor(data.fresh_up_devices/data.enabled_devices*1000)/10)+'%':'—')
  // Full-resolution originals: actual API/database, no response replacement or DOM styling injection.
  await capture(page,theme==='dark'?52:54,'NOC dashboard · '+theme,viewport)
  const size=await page.evaluate(()=>({width:innerWidth,documentWidth:document.documentElement.scrollWidth}))
  evidence.push({viewport:viewport.name,theme,...size});expect(size.documentWidth).toBeLessThanOrEqual(size.width)
  await page.getByRole('button',{name:'Search authorized resources'}).click()
  const dialog=page.getByRole('dialog',{name:'Search workspace'});await expect(dialog).toBeVisible()
  const input=page.getByLabel('Search devices, towers and navigation');await expect(input).toBeFocused()
  await input.fill('FCC BDC');await expect(dialog.getByRole('button',{name:/FCC BDC/})).toBeVisible()
  await page.keyboard.press('Escape');await expect(dialog).toHaveCount(0)
  await expect(page.getByRole('button',{name:'Search authorized resources'})).toBeFocused()
  if(viewport.name==='mobile'){
   await page.getByRole('button',{name:'Open navigation',exact:true}).click()
   const navigation=page.getByRole('dialog',{name:'Application navigation'});await expect(navigation).toBeVisible()
   await expect(navigation.getByRole('button',{name:'Close navigation'})).toBeFocused()
   await page.keyboard.press('Shift+Tab');await expect(navigation.getByRole('button',{name:'Log out',exact:true})).toBeFocused()
   await page.keyboard.press('Escape');await expect(page.getByRole('button',{name:'Open navigation',exact:true})).toBeFocused()
  }else{
   await page.getByRole('button',{name:'Collapse sidebar'}).click();await expect(workspace).toHaveClass(/noc-compact/)
   await page.getByRole('button',{name:'Expand sidebar'}).click()
  }
  await page.getByRole('button',{name:theme==='dark'?'Switch to light theme':'Switch to dark theme'}).click()
  await page.reload();await expect(workspace).toHaveAttribute('data-ui-theme',theme==='dark'?'light':'dark')
  expect(errors).toEqual([]);await context.close()
 }
 const context=await browser.newContext({viewport:{width:1024,height:768},deviceScaleFactor:1})
 const page=await context.newPage();await page.goto('/');await page.getByLabel('Username',{exact:true}).fill('acceptance');await page.getByLabel('Password',{exact:true}).fill(env.ADMIN_PASSWORD);await page.getByRole('button',{name:'Sign in',exact:true}).click();await expect(page.locator('h1')).toHaveText('Dashboard')
 await capture(page,55,'NOC dashboard · tablet',{name:'tablet',width:1024,height:768})
 expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(1024)
 await context.close()
 fs.writeFileSync(path.join(process.env.NOC_GUI_OUTPUT!,'stage-one-runtime.json'),JSON.stringify({page_errors:[],evidence,scope:'Actual synthetic PostgreSQL-backed application; owner approval pending'},null,2))
})

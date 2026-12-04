import {test,expect} from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'
import {nav,routes} from '../src/ui/navigation'
test.skip(process.env.NOC_GUI_PREVIEW!=='true','Actual isolated seeded application required')
async function signIn(page:any){const env=Object.fromEntries(fs.readFileSync(path.join(process.env.NOC_ACCEPTANCE_STATE!,'acceptance.env'),'utf8').trim().split('\n').map(l=>{const i=l.indexOf('=');return[l.slice(0,i),l.slice(i+1)]}));await page.goto('/');await page.getByLabel('Username',{exact:true}).fill('acceptance');await page.getByLabel('Password',{exact:true}).fill(env.ADMIN_PASSWORD);await page.getByRole('button',{name:'Sign in',exact:true}).click();await expect(page.locator('h1')).toHaveText('Dashboard')}
test('device pagination, searching and structured provider contracts preserve safety',async({page})=>{
 await signIn(page);await page.getByRole('navigation',{name:'Main navigation'}).getByRole('button',{name:'Devices',exact:true}).click()
 const inventory=page.getByRole('region',{name:'Device inventory',exact:true});expect(await inventory.locator('tbody tr').count()).toBeLessThanOrEqual(25)
 await inventory.getByRole('button',{name:'Next device page'}).click();expect(await inventory.locator('tbody tr').count()).toBeLessThanOrEqual(25)
 const gui=JSON.parse(fs.readFileSync(path.join(process.env.NOC_ACCEPTANCE_STATE!,'gui-fixture.json'),'utf8'));const token=await page.evaluate(()=>localStorage.getItem('nwo_token'));const response=await page.request.get('/api/devices',{headers:{Authorization:`Bearer ${token}`}});expect(response.ok()).toBe(true);const target=(await response.json()).find((d:any)=>d.id===gui.cellular_device_id);expect(target?.name).toBe('Synthetic RB5009 / LTE evidence')
 await inventory.getByLabel('Search devices',{exact:true}).fill(target.name);await expect(inventory.getByRole('button',{name:target.name,exact:true})).toBeVisible()
 await page.getByRole('navigation',{name:'Main navigation'}).getByRole('button',{name:'Notifications',exact:true}).click()
 const sms=page.getByRole('region',{name:'Native SMS provider administration',exact:true});await expect(sms).toContainText('Host transport: disabled')
 await sms.getByLabel('Native provider',{exact:true}).selectOption('twilio');await sms.getByLabel('Twilio API Key SID',{exact:true}).fill('SK-synthetic-unsaved-layout-only')
 await sms.getByLabel('Native provider',{exact:true}).selectOption('telnyx');await expect(sms.getByLabel('Telnyx API key',{exact:true})).toHaveValue('');await expect(sms.getByLabel('Telnyx webhook Ed25519 public key',{exact:true})).toHaveValue('')
 await expect(sms.getByRole('button',{name:'Authorize configured provider (no message sent)',exact:true})).toBeDisabled()
 const slack=page.getByRole('region',{name:'Native Slack administration',exact:true});await expect(slack.getByLabel('Approved workspace ID',{exact:true})).toBeVisible();await expect(slack.getByRole('button',{name:'Authorize configured Slack provider',exact:true})).toBeDisabled()
})
test('all standalone modules retain one main landmark and shared light theme',async({page})=>{
 await signIn(page);await page.getByRole('button',{name:'Switch to light theme'}).click()
 for(const query of ['applications','network-roi','monitoring-analytics','unified','planning','fiber-integration','maintenance','fcc-bdc','customer-status','field']){
  await page.goto('/?'+query+'=home');await expect(page.locator('.noc-workspace')).toHaveAttribute('data-ui-theme','light');await expect(page.locator('h1')).toHaveCount(1);await expect(page.getByRole('main')).toHaveCount(1);await expect(page.getByRole('navigation',{name:'Main navigation'})).toBeAttached()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
 }
 await page.getByRole('button',{name:'Notification center',exact:true}).click()
 await expect(page.getByRole('region',{name:'Notification summary'})).toContainText('Alert evidence is not loaded in this module')
 await expect(page.getByRole('region',{name:'Notification summary'})).not.toContainText('No alerts in the loaded response')
})

for(const theme of ['dark','light'])test(`every canonical route retains landmarks and ${theme} theme`,async({browser})=>{
 test.setTimeout(900000)
 const context=await browser.newContext({viewport:{width:390,height:844},colorScheme:theme as 'dark'|'light'})
 const page=await context.newPage();await page.addInitScript(t=>localStorage.setItem('noc.ui.theme',JSON.stringify(t)),theme)
 await signIn(page)
 for(const [id] of nav){
  await page.goto(routes[id]?'/?'+routes[id]+'=home':'/?workspace='+id)
  await expect(page.locator('.noc-workspace')).toHaveAttribute('data-ui-theme',theme)
  await expect(page.locator('h1')).toHaveCount(1);await expect(page.getByRole('main')).toHaveCount(1)
  const menu=page.getByRole('button',{name:'Open navigation',exact:true});await menu.focus();await page.keyboard.press('Enter')
  await expect(page.getByRole('navigation',{name:'Main navigation'})).toBeVisible()
  await page.keyboard.press('Escape');await expect(menu).toBeFocused()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`document overflow on ${id}/${theme}`).toBe(true)
 }
 await context.close()
})

test('readiness remains private, read-only and distinct from live acceptance',async({page})=>{
 await signIn(page)
 const writes:string[]=[];page.on('request',r=>{if(r.url().includes('/integrations/readiness')&&r.method()!=='GET')writes.push(r.method())})
 await page.goto('/?workspace=settings')
 const panel=page.getByRole('region',{name:'Hardware and integration readiness',exact:true})
 await expect(panel.getByRole('table')).toBeVisible()
 await expect(panel).toContainText('Production NO-GO')
 await panel.getByLabel('Search loaded rows',{exact:true}).fill('Wave')
 await expect(panel.getByRole('row').filter({hasText:'Ubiquiti Wave'})).toContainText('BLOCKED')
 await panel.locator('summary').first().click()
 await expect(panel).toContainText('Not verified')
 for(const width of [390,1024,1920]){
  await page.setViewportSize({width,height:844})
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
 }
 expect(writes).toEqual([])
})

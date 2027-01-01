// Real installed Ubuntu guest through pinned SSH; no replacement DOM/API responses.
import {chromium, expect} from '../../frontend/node_modules/@playwright/test/index.mjs';
import fs from 'node:fs';
import path from 'node:path';
let raw=''; for await(const chunk of process.stdin) raw+=chunk;
const {username,password,output}=JSON.parse(raw);
const browser=await chromium.launch({headless:true});
let phase='login',observation='';
const checkpoint=name=>{phase=name;fs.writeFileSync(path.join(output,'installed-browser-progress.json'),JSON.stringify({phase:name,status:'in_progress',production_authorized:false})+'\n');};
try {
  const page=await browser.newPage({viewport:{width:1920,height:1080},ignoreHTTPSErrors:false});
  const errors=[]; page.on('pageerror',()=>errors.push('pageerror'));
  await page.route('**/*',route=>new URL(route.request().url()).hostname==='localhost'?route.continue():route.abort());
  await page.goto('https://localhost:18090/?workspace=settings');
  await expect(page.getByLabel('Username',{exact:true})).toBeVisible();
  await page.screenshot({path:path.join(output,'installed-login.png'),fullPage:true});
  await page.getByLabel('Username',{exact:true}).fill(username);
  await page.getByLabel('Password',{exact:true}).fill(password);
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await expect(page.getByLabel('First-time setup guide',{exact:true})).toBeVisible({timeout:60000});
  await page.screenshot({path:path.join(output,'installed-first-login-setup.png'),fullPage:true});
  await page.goto('https://localhost:18090/');
  await expect(page.getByRole('button',{name:'Sign in',exact:true})).toHaveCount(0);
  await expect(page.locator('.noc-workspace')).toBeVisible({timeout:30000});
  await page.screenshot({path:path.join(output,'installed-dashboard.png'),fullPage:true});
  const token=await page.evaluate(()=>localStorage.getItem('nwo_token'));
  const get=async path=>{
    const response=await page.request.get('https://localhost:18090/api'+path,{headers:{Authorization:`Bearer ${token}`}});
    if(!response.ok())throw Error('Installed authenticated core API failed: '+path+' / '+response.status());
    return response.json();
  };
  checkpoint('customer_health_api');
  // The reboot also restarted both synthetic routers. Their lower uptime correctly
  // resets alert evidence, so nothing measured before the reboot may satisfy this
  // check: both routers must be confirmed again from new samples (three each).
  const startedAt=Date.now();let summary,confirmed=0,waited=0;
  for(;;){
    summary=await get('/customer-health/summary');
    if(!summary.counts_reconciled)throw Error('Installed core customer health did not reconcile');
    const routers=(await get('/devices')).filter(d=>d.name.startsWith('Synthetic core router ')).map(d=>d.id);
    const services=(await get('/customer-health?limit=100')).items.filter(s=>routers.includes(s.device_id));
    confirmed=services.filter(s=>['degraded','intermittent'].includes(s.health.state)).length;
    waited=Math.round((Date.now()-startedAt)/1000);
    observation=`confirmed_routers=${confirmed} attention=${summary.services_requiring_attention} waited_seconds=${waited}`;
    if(routers.length===2&&confirmed===2&&summary.services_requiring_attention>=2)break;
    if(waited>=300)throw Error('Installed routers were not confirmed again after the reboot');
    await new Promise(r=>setTimeout(r,5000));
  }
  const attentionMatches=()=>expect(async()=>{
    const current=await get('/customer-health/summary');
    expect(current.services_requiring_attention).toBeGreaterThanOrEqual(2);
    await page.reload();
    await expect(page.getByText('Requiring attention',{exact:true}).locator('..').locator('strong')).toHaveText(String(current.services_requiring_attention),{timeout:10000});
  }).toPass({timeout:60000});
  checkpoint('readiness_api');
  const readiness=await get('/integrations/readiness');
  if(readiness.operational_worker?.state!=='core_readonly_fixture')throw Error('Controlled fixture worker was not reported explicitly');
  checkpoint('fleet_inventory_api');
  const inventory=await get('/devices');
  const native=inventory.filter(d=>d.name.startsWith('Synthetic core router '));
  if(native.length!==2)throw Error('Installed native fleet inventory mismatch');
  checkpoint('native_advanced_api');
  const advanced=await Promise.all(native.map(d=>get('/cellular/devices/'+d.id+'/advanced')));
  if(advanced.map(a=>a.observation?.routeros_major).sort().join(',')!=='6,7'
      ||advanced.some(a=>!a.observation?.resources?.connection_tracking||!a.observation?.resources?.ospf_neighbors)){
    throw Error('Installed native fleet advanced observations are missing');
  }
  checkpoint('core_screenshots');
  const coreShots=[];
  for(const [view,name] of [['customerHealth','Customer Health'],['settings','Read-only integration readiness']]){
    await page.goto('https://localhost:18090/?workspace='+view);
    await expect(page.locator('.noc-workspace')).toBeVisible();
    if(view==='customerHealth'){
      await expect(page.getByRole('heading',{name:/Customer Health/i}).first()).toBeVisible();
      await attentionMatches();
    }
    if(view==='settings')await expect(page.getByText(/Collector worker: core readonly fixture/)).toBeVisible();
    await page.screenshot({path:path.join(output,'installed-core-'+view+'.png'),fullPage:true});
    coreShots.push('installed-core-'+view+'.png');
  }
  await page.goto('https://localhost:18090/?workspace=rf');
  await page.getByLabel('Device',{exact:true}).selectOption(String(native[0].id));
  await expect(page.getByRole('heading',{name:'Advanced MikroTik / LTE / 5G evidence'})).toBeVisible();
  await expect(page.getByText(/RouterOS [67]; missing hardware sensors/)).toBeVisible();
  const nativeMetrics=page.getByLabel('Native RouterOS operating metrics',{exact:true});
  await expect(nativeMetrics.getByText('82 %',{exact:true})).toBeVisible();
  await expect(nativeMetrics.getByRole('table',{name:'Native RouterOS interface counters and rates'}).getByText('*1',{exact:true})).toBeVisible();
  await page.screenshot({path:path.join(output,'installed-core-native.png'),fullPage:true});
  coreShots.push('installed-core-native.png');
  await page.setViewportSize({width:390,height:844});
  await page.goto('https://localhost:18090/?workspace=customerHealth');
  await expect(page.getByRole('heading',{name:/Customer Health/i}).first()).toBeVisible();
  await attentionMatches();
  if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1))throw Error('Installed core mobile document overflow');
  await page.screenshot({path:path.join(output,'installed-core-mobile.png'),fullPage:true});
  coreShots.push('installed-core-mobile.png');
  if(errors.length)throw Error('Installed GUI raised '+errors.length+' uncaught exceptions');
  fs.writeFileSync(path.join(output,'installed-browser.json'),JSON.stringify({
    status:'PASS',actual_installed_guest:true,tls_verification:true,first_login:true,
    first_run_guide:true,dashboard:true,post_reboot_routers_confirmed:confirmed,post_reboot_confirmation_seconds:waited,core_readonly_fixture:true,customer_health_counts_reconciled:true,
    simultaneous_native_devices:native.length,uncaught_errors:errors.length,production_authorized:false},null,2)+'\n');
  fs.writeFileSync(path.join(output,'installed-gallery.html'),'<h1>Actual Ubuntu installed application — synthetic read-only fixtures</h1>'+['installed-login.png','installed-first-login-setup.png','installed-dashboard.png',...coreShots].map(n=>'<figure><figcaption>'+n+'</figcaption><img style="max-width:100%" src="'+n+'"></figure>').join(''));
}catch(error){
  fs.writeFileSync(path.join(output,'installed-browser-progress.json'),JSON.stringify({phase,status:'FAIL',observation,error_type:error.constructor.name,production_authorized:false})+'\n');
  throw error;
}finally {await browser.close();}

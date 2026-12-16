// Real installed Ubuntu guest through pinned SSH; no replacement DOM/API responses.
import {chromium, expect} from '../../frontend/node_modules/@playwright/test/index.mjs';
import fs from 'node:fs';
import path from 'node:path';
let raw=''; for await(const chunk of process.stdin) raw+=chunk;
const {username,password,output}=JSON.parse(raw);
const browser=await chromium.launch({headless:true});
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
  if(errors.length)throw Error('Installed GUI raised '+errors.length+' uncaught exceptions');
  fs.writeFileSync(path.join(output,'installed-browser.json'),JSON.stringify({
    status:'PASS',actual_installed_guest:true,tls_verification:true,first_login:true,
    first_run_guide:true,dashboard:true,uncaught_errors:errors.length,production_authorized:false},null,2)+'\n');
  fs.writeFileSync(path.join(output,'installed-gallery.html'),'<h1>Actual Ubuntu installed application</h1>'+['installed-login.png','installed-first-login-setup.png','installed-dashboard.png'].map(n=>'<figure><figcaption>'+n+'</figcaption><img style="max-width:100%" src="'+n+'"></figure>').join(''));
}finally {await browser.close();}

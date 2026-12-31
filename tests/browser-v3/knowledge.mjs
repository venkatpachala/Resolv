import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { mkdirSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test } from 'node:test';
import { chromium } from 'playwright';
import { fixtureAccess } from './fixture.mjs';
const base = process.env.E2E_BASE_URL || 'http://127.0.0.1:18080';
const evidence = resolve(process.env.E2E_EVIDENCE_DIR || '../../artifacts/browser-v3');
const text = 'Returns are accepted within thirty days in original packaging. Shipping takes five business days.';

async function merchant(context) {
  const email = randomUUID() + '@example.test', password = randomUUID();
  const pending = await context.request.post(base+'/signup', {data:{email,password,brand:'Knowledge fixture'}});
  assert.equal(pending.status(),202);
  const verified = await context.request.post(base+'/v1/auth/verify-email', {
    headers:{'X-CSRF-Token':(await pending.json()).csrf_token}, data:{code:fixtureAccess('verification',email).code}});
  assert.equal(verified.status(),200);
  const proof = (await context.cookies()).find(c=>c.name==='d2c_csrf').value;
  assert.equal((await context.request.put(base+'/v1/desk/settings',{
    headers:{'X-CSRF-Token':proof, Origin:new URL(base).origin},
    data:{brand_name:'Knowledge fixture',website_url:'shop.example.test',support_email:'support@example.test'}})).status(),200);
  return {email,password,tenant:(await verified.json()).tenant_id};
}
async function confirm(page) {
  await page.waitForURL('**/app/knowledge/review/**');
  await page.getByRole('button',{name:'Confirm and publish',exact:true}).click();
}

test('V3 knowledge onboarding, review, publication, history, restore, delete, PDF and isolation', {timeout:120000},async()=>{
  const browser = await chromium.launch();
  const context = await browser.newContext();
  await context.route('**/*',r=>new URL(r.request().url()).origin===new URL(base).origin?r.continue():r.abort());
  const events=[],errors=[];
  try {
    const account = await merchant(context);
    const page = await context.newPage();
    page.on('pageerror',e=>errors.push(e.name));
    page.on('response',r=>{
      const u=new URL(r.url());
      if(u.origin===new URL(base).origin)events.push({path:u.pathname.replace(/snap_[^/]+/g,'[version]'),status:r.status(),method:r.request().method()});
    });
    // Actual login screen and canonical persisted setup redirect.
    await context.clearCookies();
    await page.goto(base+'/login');
    await page.getByLabel('Email',{exact:true}).fill(account.email);
    await page.getByLabel('Password',{exact:true}).fill(account.password);
    await page.getByRole('button',{name:'Log in',exact:true}).click();
    await page.waitForURL('**/app/setup/policies');
    await page.getByRole('link',{name:'Knowledge',exact:true}).count();
    await page.getByLabel('Policy name',{exact:true}).fill('Returns fixture');
    await page.getByLabel('Policy text',{exact:true}).fill(text);
    await page.getByRole('button',{name:'Read policy',exact:true}).click();
    await page.waitForURL('**/app/knowledge/review/**');
    const reviewUrl=page.url();
    assert.equal((await (await context.request.get(base+'/v1/desk/setup')).json()).policies_available,false);
    await page.reload();
    assert.equal(await page.getByLabel('Source text (read only)').inputValue(),text);
    await confirm(page);
    await page.waitForURL('**/app/setup/policies');
    assert.equal((await (await context.request.get(base+'/v1/desk/setup')).json()).policies_available,true);
    await page.getByRole('link',{name:'Manage published policies and drafts'}).click();
    await page.getByRole('link',{name:'Edit / history'}).click();
    const policyUrl=page.url();
    const doc=new URL(policyUrl).pathname.split('/').at(-1);
    const first=(await (await context.request.get(base+`/v1/knowledge/${doc}/active`)).json()).active_version_id;
    const stale=await context.newPage();
    await stale.goto(policyUrl);
    await page.getByLabel('Policy text',{exact:true}).fill('Returns require a receipt and inspection within seven days.');
    await page.getByRole('button',{name:'Review changes',exact:true}).click();
    await confirm(page);
    await page.waitForURL('**/app/knowledge/policy/**');
    await stale.getByLabel('Policy text',{exact:true}).fill('Stale changes must not publish.');
    const denied=stale.waitForResponse(r=>r.request().method()==='POST'&&r.url()===policyUrl);
    await stale.getByRole('button',{name:'Review changes',exact:true}).click();
    assert.equal((await denied).status(),409);
    await stale.getByRole('heading',{name:'Policy changed',exact:true}).waitFor();
    assert.equal(await stale.getByLabel('Your unsaved text (copy before leaving)').inputValue(),'Stale changes must not publish.');
    await stale.close();
    await page.getByRole('button',{name:'Version history',exact:true}).click();
    // Declining the confirmation must change nothing.
    page.once('dialog',d=>d.dismiss());
    await page.getByRole('button',{name:'Restore version',exact:true}).click();
    assert.notEqual((await (await context.request.get(base+`/v1/knowledge/${doc}/active`)).json()).active_version_id,first);
    page.once('dialog',d=>d.accept());
    await page.getByRole('button',{name:'Restore version',exact:true}).click();
    await page.waitForURL('**?history=1');
    assert.equal((await (await context.request.get(base+`/v1/knowledge/${doc}/active`)).json()).active_version_id,first);
    await page.getByRole('button',{name:'Close',exact:true}).click();
    page.once('dialog',d=>d.accept());
    await page.getByRole('button',{name:'Delete policy',exact:true}).click();
    await page.waitForURL('**?history=1');
    assert.equal((await (await context.request.get(base+`/v1/knowledge/${doc}/active`)).json()).deleted,true);
    assert.equal(await page.getByRole('button',{name:'Undo deletion',exact:true}).count(),1);
    await page.getByRole('button',{name:'Undo deletion',exact:true}).click();
    await page.waitForURL('**?history=1');
    const undone=(await (await context.request.get(base+`/v1/knowledge/${doc}/active`)).json());
    assert.equal(undone.deleted,false);
    assert.equal(undone.active_version_id,first);
    await page.getByRole('button',{name:'Close',exact:true}).click();
    await page.locator('summary').filter({hasText:'Replace with PDF'}).click();
    await page.locator('input[type=file]').setInputFiles(resolve('../../artifacts/pilot-policy.pdf'));
    await page.getByRole('button',{name:'Review PDF replacement',exact:true}).click();
    await page.waitForURL('**/app/knowledge/review/**');
    assert.match(await page.getByLabel('Source text (read only)').inputValue(),/photographs/);
    await confirm(page);
    await page.waitForURL('**/app/knowledge/policy/**');
    const replacement=await (await context.request.get(base+`/v1/knowledge/${doc}/versions`)).json();
    assert.equal(replacement.versions.find(v=>v.version_id===replacement.active_version_id).source_type,'pdf');
    const stranger=await browser.newContext();
    await merchant(stranger);
    assert.equal((await stranger.request.get(reviewUrl)).status(),404);
    assert.equal((await stranger.request.get(policyUrl)).status(),404);
    await stranger.close();
    await page.goto(base+'/app/knowledge/add?tab=pdf');
    await page.locator('input[type=file]').setInputFiles(resolve('../../artifacts/pilot-policy.pdf'));
    await page.getByRole('button',{name:'Read policy',exact:true}).click();
    await page.waitForURL('**/app/knowledge/review/**');
    assert.match(await page.getByLabel('Source text (read only)').inputValue(),/photographs/);
    await page.getByRole('button',{name:'Cancel draft',exact:true}).click();
    await page.waitForURL('**/app/knowledge');
    await page.goto(base+'/app/knowledge/add?tab=pdf');
    await page.locator('input[type=file]').setInputFiles({name:'broken.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF-broken')});
    const failedPdf=page.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/app/knowledge/import');
    await page.getByRole('button',{name:'Read policy',exact:true}).click();
    assert.equal((await failedPdf).status(),422);
    await page.getByRole('alert').waitFor();
    await page.goto(base+'/app/knowledge/add?tab=link');
    await page.getByLabel('Public HTTPS policy URL').fill('https://policies.example.test/returns');
    await page.getByRole('button',{name:'Read policy',exact:true}).click();
    await page.waitForURL('**/app/knowledge/review/**');
    assert.match(await page.getByLabel('Source text (read only)').inputValue(),/Synthetic website returns/);
    assert.doesNotMatch(await page.getByLabel('Source text (read only)').inputValue(),/untrusted active content/);
    await confirm(page);
    await page.waitForURL('**/app/knowledge/policy/**');
    const inventory=await (await context.request.get(base+'/v1/desk/knowledge/coverage')).json();
    for (const suffix of ['empty','timeout','badtype','loop']) {
      await page.goto(base+'/app/knowledge/add?tab=link');
      await page.getByLabel('Public HTTPS policy URL').fill('https://policies.example.test/'+suffix);
      const failed=page.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/app/knowledge/import');
      await page.getByRole('button',{name:'Read policy',exact:true}).click();
      assert.equal((await failed).status(),422);
      await page.getByRole('alert').waitFor();
      assert.deepEqual(await (await context.request.get(base+'/v1/desk/knowledge/coverage')).json(),inventory);
    }
    await page.goto(base+'/app/knowledge/add?tab=link');
    await page.getByLabel('Policy name',{exact:true}).fill('Redirect fixture');
    await page.getByLabel('Public HTTPS policy URL').fill('https://policies.example.test/redirect');
    await page.getByRole('button',{name:'Read policy',exact:true}).click();
    await page.waitForURL('**/app/knowledge/review/**');
    const cancelledUrl=page.url();
    assert.doesNotMatch(await page.getByLabel('Source text (read only)').inputValue(),/irrelevant navigation/);
    await page.getByRole('button',{name:'Cancel draft',exact:true}).click();
    await page.waitForURL('**/app/knowledge');
    await page.goto(base+'/app/knowledge/add?tab=link');
    await page.getByLabel('Policy name',{exact:true}).fill('Redirect fixture');
    await page.getByLabel('Public HTTPS policy URL').fill('https://policies.example.test/redirect');
    await page.getByRole('button',{name:'Read policy',exact:true}).click();
    await page.waitForURL('**/app/knowledge/review/**');
    assert.notEqual(page.url(),cancelledUrl);
    await confirm(page);
    await page.waitForURL('**/app/knowledge/policy/**');
    await page.goto(base+'/app/knowledge?view=coverage');
    await page.getByRole('heading',{name:'Coverage has not been evaluated'}).waitFor();
    await page.goto(base+'/app/knowledge?view=unanswered');
    await page.getByRole('heading',{name:'Unanswered-question curation is unavailable'}).waitFor();
    await page.goto(base+'/app/knowledge/add?tab=link');
    await page.getByLabel('Public HTTPS policy URL').fill('https://127.0.0.1/private');
    const blocked=page.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/app/knowledge/import');
    await page.getByRole('button',{name:'Read policy',exact:true}).click();
    assert.equal((await blocked).status(),422);
    await page.getByRole('alert').waitFor();
    await page.setViewportSize({width:390,height:844});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    await page.getByLabel('Policy name',{exact:true}).focus();
    assert.equal(await page.getByLabel('Policy name',{exact:true}).evaluate(e=>document.activeElement===e),true);
    mkdirSync(evidence,{recursive:true});
    await page.screenshot({path:resolve(evidence,'knowledge-mobile.png')});
    for (const path of [base+'/app/knowledge', policyUrl, reviewUrl]) {
      await page.goto(path);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    }
    assert.deepEqual(errors,[]);
  } finally {
    mkdirSync(evidence,{recursive:true});
    writeFileSync(resolve(evidence,'knowledge-network.json'),JSON.stringify({events,pageErrors:errors},null,2));
    await context.close(); await browser.close();
  }
});

test('V3 knowledge failures: oversized file, failed replacement, expired session, double submit, mobile list', {timeout:120000},async()=>{
  const browser = await chromium.launch();
  const context = await browser.newContext();
  await context.route('**/*',r=>new URL(r.request().url()).origin===new URL(base).origin?r.continue():r.abort());
  const errors=[],imports=[];
  try {
    const account = await merchant(context);
    const page = await context.newPage();
    page.on('pageerror',e=>errors.push(e.name));
    page.on('request',r=>{if(r.method()==='POST'&&new URL(r.url()).pathname.startsWith('/app/knowledge/'))imports.push(new URL(r.url()).pathname)});
    await page.goto(base+'/app/knowledge');
    await page.getByText('Nothing here yet. Add text, a PDF or a public policy page.').waitFor();

    await page.goto(base+'/app/knowledge/add?tab=pdf');
    await page.locator('input[type=file]').setInputFiles({name:'huge.pdf',mimeType:'application/pdf',buffer:Buffer.alloc(8*1024*1024+1,'%')});
    await page.getByText('That file is over 8 MB. Choose a smaller PDF.').waitFor();
    await page.getByRole('button',{name:'Read policy',exact:true}).click();
    assert.equal(imports.length,0);

    await page.goto(base+'/app/knowledge/add');
    await page.getByLabel('Policy name',{exact:true}).fill('A very long returns and exchanges policy name for narrow screens');
    await page.getByLabel('Policy text',{exact:true}).fill(text);
    await page.getByRole('button',{name:'Read policy',exact:true}).dblclick();
    await page.waitForURL('**/app/knowledge/review/**');
    await page.getByRole('button',{name:'Confirm and publish',exact:true}).dblclick();
    await page.waitForURL('**/app/knowledge/policy/**');
    const policyUrl=page.url(), doc=new URL(policyUrl).pathname.split('/').at(-1);
    assert.equal(imports.filter(p=>p==='/app/knowledge/import').length,1);
    assert.equal(imports.filter(p=>p.endsWith('/confirm')).length,1);

    await page.locator('summary').filter({hasText:'Replace with PDF'}).click();
    await page.locator('input[type=file]').setInputFiles({name:'broken.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF-broken')});
    await page.getByRole('button',{name:'Review PDF replacement',exact:true}).click();
    await page.getByRole('alert').filter({hasText:'The published policy has not changed.'}).waitFor();
    assert.equal(await page.locator('input[name=document_id]').inputValue(),doc);

    // Session ends while the merchant is on the page; the form post leads to login and back.
    await page.goto(policyUrl);
    await context.clearCookies();
    page.once('dialog',d=>d.accept());
    await page.getByRole('button',{name:'Delete policy',exact:true}).click();
    await page.waitForURL('**/login**');
    await page.getByLabel('Email',{exact:true}).fill(account.email);
    await page.getByLabel('Password',{exact:true}).fill(account.password);
    await page.getByRole('button',{name:'Log in',exact:true}).click();
    await page.waitForURL(policyUrl);
    assert.equal((await (await context.request.get(base+`/v1/knowledge/${doc}/active`)).json()).deleted,false);

    page.once('dialog',d=>d.accept());
    await page.getByRole('button',{name:'Delete policy',exact:true}).click();
    await page.waitForURL('**?history=1');
    await page.goto(policyUrl);
    await page.getByText('This policy is deleted.').waitFor();
    await page.setViewportSize({width:390,height:844});
    mkdirSync(evidence,{recursive:true});
    await page.screenshot({path:resolve(evidence,'knowledge-deleted-mobile.png')});
    await page.getByRole('button',{name:'Bring policy back',exact:true}).click();
    await page.waitForURL('**?history=1');
    assert.equal((await (await context.request.get(base+`/v1/knowledge/${doc}/active`)).json()).deleted,false);

    await page.goto(base+'/app/knowledge');
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    assert.equal(await page.locator('.table').evaluate(t=>t.scrollWidth<=t.parentElement.clientWidth),true);
    await page.screenshot({path:resolve(evidence,'knowledge-list-mobile.png')});
    await page.setViewportSize({width:1280,height:800});
    await page.screenshot({path:resolve(evidence,'knowledge-list.png')});
    await page.goto(base+'/app/knowledge/policy/snap_missing');
    await page.getByRole('link',{name:'Back to Knowledge',exact:true}).waitFor();
    assert.deepEqual(errors,[]);
  } finally {
    await context.close(); await browser.close();
  }
});

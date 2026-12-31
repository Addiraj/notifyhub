const { test, expect } = require('@playwright/test');
const fs = require('fs');
const path = require('path');
const credentialText = fs.readFileSync(path.resolve(__dirname, '../backend/.env.dev-admin'), 'utf8');
const credentials = Object.fromEntries(credentialText.trim().split(/\r?\n/).map(line => { const index = line.indexOf('='); return [line.slice(0,index), line.slice(index+1)]; }));
const api = 'http://127.0.0.1:8000/api';

test('admin matrix and login/logout dispatch on isolated mock database', async ({ page, request }) => {
  test.setTimeout(180000);
  await page.goto('http://localhost:5173/');
  await page.getByLabel('Email address').fill(credentials.NOTIFYHUB_DEV_ADMIN_EMAIL);
  await page.getByLabel('Password', {exact:true}).fill(credentials.NOTIFYHUB_DEV_ADMIN_PASSWORD);
  await page.getByRole('button', {name:'Sign in'}).click();
  await expect(page.getByRole('heading', {name:'Notification settings'})).toBeVisible();
  await expect(page.getByText('Login', {exact:true})).toBeVisible();
  await expect(page.getByText('Logout', {exact:true})).toBeVisible();

  const auth = await request.post(`${api}/auth/login/`, {data:{email:credentials.NOTIFYHUB_DEV_ADMIN_EMAIL,password:credentials.NOTIFYHUB_DEV_ADMIN_PASSWORD}});
  expect(auth.ok()).toBeTruthy();
  const admin = await auth.json();
  const headers = {Authorization:`Bearer ${admin.access}`};
  const triggerRes = await request.get(`${api}/triggers/`, {headers});
  const triggers = (await triggerRes.json()).results;
  const userEmail = `qa-${Date.now()}@example.test`;
  const userPassword = 'Audit-Test-7362-Strong!';
  expect((await request.post(`${api}/auth/register/`, {data:{name:'QA User',email:userEmail,phone_number:'+15551234567',password:userPassword}})).status()).toBe(201);
  const templates = {};
  const existingTemplates = (await (await request.get(`${api}/templates/`,{headers})).json()).results;
  for (const trigger of triggers) {
    for (const channel of ['whatsapp','email','web_push']) {
      const payload = {trigger:trigger.id,channel,name:`QA ${trigger.slug} ${channel}`,title:channel==='whatsapp'?'':`QA ${trigger.slug}`,body:`${trigger.slug} message for {{${channel==='whatsapp'?'1':'name'}}}`,variable_mapping:channel==='whatsapp'?{'1':'name'}:{name:'name'},whatsapp_examples:channel==='whatsapp'?{'1':'Sam'}:{},enabled:true};
      const existing = existingTemplates.find(item=>item.trigger===trigger.id && item.channel===channel);
      const response = existing ? await request.patch(`${api}/templates/${existing.id}/`, {headers,data:payload}) : await request.post(`${api}/templates/`, {headers,data:payload});
      expect(response.status()).toBe(existing ? 200 : 201);
      templates[`${trigger.slug}-${channel}`] = await response.json();
    }
  }
  await page.reload();
  // Sessions are intentionally kept in memory; sign in again after reload.
  await page.getByLabel('Email address').fill(credentials.NOTIFYHUB_DEV_ADMIN_EMAIL);
  await page.getByLabel('Password', {exact:true}).fill(credentials.NOTIFYHUB_DEV_ADMIN_PASSWORD);
  await page.getByRole('button', {name:'Sign in'}).click();
  await expect(page.getByText('QA login email')).toBeVisible();
  await expect(page.getByText('QA logout web_push')).toBeVisible();
  const loginEmail = templates['login-email'];
  const emailCell = page.locator('tr').filter({hasText:'QA login email'}).locator('td').nth(2);
  await emailCell.getByRole('button',{name:'Edit'}).click();
  await page.getByLabel('Message body').fill('Updated login message for {{name}}');
  await page.getByRole('button',{name:'Save template'}).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  expect((await (await request.get(`${api}/templates/${loginEmail.id}/`,{headers})).json()).body).toBe('Updated login message for {{name}}');
  page.on('dialog',dialog=>dialog.accept());
  await emailCell.getByRole('button',{name:'Test send'}).click();
  await page.getByRole('button',{name:'Send test'}).click();
  await expect(page.getByText('Mock result: no real message was sent.')).toBeVisible();
  await page.getByRole('button',{name:'Close dialog'}).click();
  // The UI test-send above used one of the five per-minute requests.
  let sendsInWindow = 1;
  for (const trigger of ['login','logout']) {
    for (const channel of ['whatsapp','email','web_push']) {
      if (sendsInWindow === 5) { await page.waitForTimeout(61000); sendsInWindow = 0; }
      sendsInWindow++;
      const response=await request.post(`${api}/templates/${templates[`${trigger}-${channel}`].id}/test-send/`,{headers,data:{user_id:admin.user.id}});
      expect(response.status()).toBe(200);
      const log=await response.json();
      expect(log.status).toBe(channel==='email'?'mocked':'skipped');
    }
  }
  expect((await request.post(`${api}/templates/${templates['login-whatsapp'].id}/submit/`,{headers})).status()).toBe(503);
  expect((await request.post(`${api}/templates/${templates['login-whatsapp'].id}/sync/`,{headers})).status()).toBe(503);
  const login = await request.post(`${api}/auth/login/`, {data:{email:userEmail,password:userPassword}});
  expect(login.status()).toBe(200);
  const user = await login.json();
  let logs = (await (await request.get(`${api}/logs/`,{headers})).json()).results;
  expect(logs.filter(x=>x.event && x.trigger_name==='Login').slice(0,3).map(x=>x.status).sort()).toEqual(['mocked','skipped','skipped']);
  const userHeaders={Authorization:`Bearer ${user.access}`};
  expect((await request.get(`${api}/triggers/`,{headers:userHeaders})).status()).toBe(403);
  expect((await request.post(`${api}/auth/logout/`,{headers:userHeaders,data:{refresh:user.refresh}})).status()).toBe(204);
  expect((await request.post(`${api}/auth/logout/`,{headers:userHeaders,data:{refresh:user.refresh}})).status()).toBe(400);
  logs=(await (await request.get(`${api}/logs/`,{headers})).json()).results;
  expect(logs.filter(x=>x.event && x.trigger_name==='Logout').slice(0,3).map(x=>x.status).sort()).toEqual(['mocked','skipped','skipped']);
  await emailCell.getByRole('button',{name:'Disable'}).click();
  await expect(emailCell.getByRole('button',{name:'Enable'})).toBeVisible();
  const another=await request.post(`${api}/auth/login/`,{data:{email:userEmail,password:userPassword}});
  expect(another.status()).toBe(200);
  logs=(await (await request.get(`${api}/logs/`,{headers})).json()).results;
  expect(logs.find(x=>x.event && x.template===loginEmail.id).status).toBe('skipped');
  await emailCell.getByRole('button',{name:'Enable'}).click();
  await expect(emailCell.getByRole('button',{name:'Disable'})).toBeVisible();
  const afterEnable=await request.post(`${api}/auth/login/`,{data:{email:userEmail,password:userPassword}});
  expect(afterEnable.status()).toBe(200);
  logs=(await (await request.get(`${api}/logs/`,{headers})).json()).results;
  expect(logs.find(x=>x.event && x.template===loginEmail.id).status).toBe('mocked');
  await page.getByRole('button',{name:'My Profile'}).click();
  await page.getByRole('button',{name:'Sign out',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Welcome back'})).toBeVisible();
  await page.getByLabel('Email address').fill(userEmail);
  await page.getByLabel('Password',{exact:true}).fill(userPassword);
  await page.getByRole('button',{name:'Sign in'}).click();
  await expect(page.getByRole('heading',{name:'Welcome, QA User'})).toBeVisible();
  await page.getByRole('button',{name:'Sign out',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Welcome back'})).toBeVisible();
  const docs=await request.get(`${api}/docs/`);
  expect(docs.status()).toBe(200);
  expect(await docs.text()).toContain('swagger');
  expect((await request.get(`${api}/schema/`)).status()).toBe(200);
  const cors=await request.fetch(`${api}/auth/login/`,{method:'OPTIONS',headers:{Origin:'http://localhost:5173','Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'content-type'}});
  expect(cors.headers()['access-control-allow-origin']).toBe('http://localhost:5173');
  const blocked=await request.fetch(`${api}/auth/login/`,{method:'OPTIONS',headers:{Origin:'https://untrusted.example','Access-Control-Request-Method':'POST'}});
  expect(blocked.headers()['access-control-allow-origin']).toBeUndefined();
});

test('login screen remains usable at desktop and mobile widths', async ({page}) => {
  for (const width of [1440, 390]) {
    await page.setViewportSize({width,height:850});
    await page.goto('http://localhost:5173/login');
    await expect(page.getByRole('heading',{name:'Welcome back'})).toBeVisible();
    await expect(page.getByLabel('Email address')).toBeVisible();
    const overflow=await page.evaluate(()=>document.documentElement.scrollWidth > window.innerWidth);
    expect(overflow).toBeFalsy();
  }
});

test('administrator matrix remains accessible on mobile', async ({page}) => {
  await page.setViewportSize({width:390,height:850});
  await page.goto('http://localhost:5173/login');
  await page.getByLabel('Email address').fill(credentials.NOTIFYHUB_DEV_ADMIN_EMAIL);
  await page.getByLabel('Password',{exact:true}).fill(credentials.NOTIFYHUB_DEV_ADMIN_PASSWORD);
  await page.getByRole('button',{name:'Sign in'}).click();
  await expect(page.getByRole('heading',{name:'Notification settings'})).toBeVisible();
  await expect(page.getByRole('button',{name:'Notification Activity'})).toBeVisible();
  await expect(page.locator('.matrix-wrap')).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth > window.innerWidth)).toBeFalsy();
});

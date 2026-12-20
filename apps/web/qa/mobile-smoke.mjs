const {webkit, chromium, devices} = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
import assert from 'node:assert/strict';
import fs from 'node:fs';
const origin = process.env.MOBILE_QA_ORIGIN || 'http://127.0.0.1:3188';
const username = process.env.APP_USERNAME;
const password = process.env.APP_PASSWORD;
assert(username && password, 'Set APP_USERNAME and APP_PASSWORD for an isolated test server');
const output = process.env.MOBILE_QA_OUTPUT || '/tmp/cctv-mobile-qa';
fs.mkdirSync(output, { recursive: true });
(async()=>{
 const useWebkit = process.argv.includes('--webkit');
 const browser = useWebkit ? await webkit.launch() : await chromium.launch(process.env.CHROME_EXECUTABLE ? {executablePath:process.env.CHROME_EXECUTABLE} : {});
 const results=[];
 for(const device of ['iPhone 13','Pixel 7']) {
  const context=await browser.newContext({...devices[device], viewport:device==='iPhone 13'?{width:390,height:844}:{width:412,height:915}});
  const page=await context.newPage();
  const errors=[];page.on('pageerror', e=>errors.push(e.message));
  const cameras=Array.from({length:16},(_,i)=>({id:`camera_${i+1}`, name:`Camera ${i+1}`,location:`Channel ${i+1}`,channel:i+1}));
  await page.route('**/api/cameras',r=>r.fulfill({json:{cameras}}));
  let review = false;
  await page.route('**/api/events**',r=>{
    const date = new URL(r.request().url()).searchParams.get('date') || new Date().toISOString().slice(0,10);
    const events = Array.from({length:125},(_,i)=>{
      const startTime = Date.parse(date+'T'+(i===0?'23:00':'12:00')+':00Z')/1000;
      return {id:'event-'+i,label:'person',score:.83,startTime,endTime:startTime+130,camera:'camera_1',
        zones:[i===0?'counter':'entry'],description:'private description',hasClip:false,hasSnapshot:false};
    });
    return r.fulfill({json:review?{source:'frigate',events,truncated:true}:{source:'disabled',events:[]}});
  });
  await page.route('**/api/recordings**',r=>{
    const day=new URL(r.request().url()).searchParams.get('date');
    return r.fulfill({json:{recordings:[
      {start:day+' 00:00:00',end:day+' 01:00:00',kind:'continuous',events:[]},
      {start:day+' 01:05:00',end:day+' 02:00:00',kind:'continuous',events:[]}
    ],earliest:null}});
  });
  await page.route('**/api/streams/**',r=>r.fulfill({status:503,body:'Camera offline'}));
  await page.goto(origin);
  assert(page.url().includes('/login'));
  await page.getByLabel('Username').fill(username);await page.getByLabel('Password').fill(password);
  await page.getByRole('button',{name:'Unlock dashboard'}).click();
  await page.getByRole('heading',{name:'16 channels'}).waitFor();
  await page.locator('.archive-check summary').waitFor();
  assert.match(await page.locator('.archive-check').textContent(),/01:00:00.*01:05:00/);
  assert.equal(await page.locator('.quality-control .selected').innerText(),'SD sub');
  await page.getByRole('button',{name:'Grid',exact:true}).click();
  await page.getByRole('button',{name:'All',exact:true}).click();
  await page.getByText('Page 1 of 4',{exact:false}).waitFor();
  assert.equal(await page.locator('.grid-camera').count(),4);
  await page.getByRole('button',{name:'Next',exact:true}).click();
  assert.equal(await page.locator('.grid-camera').count(),4);
  assert.match(await page.locator('.grid-camera-label strong').first().innerText(),/Camera 5/);
  await page.getByText('Video unavailable',{exact:true}).first().waitFor();
  await page.getByRole('button',{name:'Reconnect video'}).first().click();
  const overflow=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,width:innerWidth}));
  assert(overflow.scroll<=overflow.width,JSON.stringify(overflow));
  await page.screenshot({path:`${output}/${useWebkit?'webkit':'chromium'}-${device.replaceAll(' ','-')}-grid.png`,fullPage:true});
  await page.evaluate(()=>window.scrollTo(0,document.body.scrollHeight));
  await page.waitForFunction(()=>document.querySelectorAll('.live-player-shell video').length===0);
  await page.evaluate(()=>window.scrollTo(0,0));
  await page.getByRole('button',{name:/^Events/}).click();
  await page.getByText('Detection is disabled',{exact:true}).waitFor();
  // Isolated server uses TIME_ZONE=UTC. Navigate back to force a fresh poll.
  review=true;
  await page.getByRole('button',{name:/^Monitor/}).click();
  await page.getByRole('button',{name:/^Events/}).click();
  await page.locator('.event-card').first().waitFor();
  assert.equal(await page.locator('.event-card').count(),60);
  await page.getByRole('button',{name:/Show more events/}).click();
  assert.equal(await page.locator('.event-card').count(),120);
  await page.locator('.event-review summary').click();
  await page.locator('[name=review-hours]').selectOption('window');
  await page.locator('[name=review-duration]').selectOption('120');
  await page.locator('[name=review-zone]').selectOption('counter');
  assert.equal(await page.locator('.event-card').count(),1);
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  const result=page.waitForEvent('download',{timeout:8000});
  await page.getByRole('button',{name:'Export filtered events (JSON)'}).click();
  const download=await result;
  assert.match(download.suggestedFilename(),/-partial.json$/);
  const rows=JSON.parse(fs.readFileSync(await download.path(),'utf8'));
  assert.equal(rows.length,1);
  assert.equal(rows[0].id,'event-0');
  assert.deepEqual(rows[0].entered_zones,['counter']);
  assert.equal('description' in rows[0],false);
  await page.getByRole('button',{name:'Reset activity filters'}).click();
  assert.equal(await page.locator('.event-card').count(),60);
  await context.setOffline(true);
  await page.getByRole('alert').filter({hasText:'You are offline'}).waitFor();
  await context.setOffline(false);
  await page.getByRole('button',{name:'Install on your phone'}).click();
  await page.getByRole('region',{name:'Install CCTV Edge'}).waitFor();
  assert.deepEqual(errors,[]);
  results.push({engine:useWebkit?'WebKit':'Chromium',device,checks:['login','recording gap','SD default','16-camera pagination','four-player limit','video error and reconnect','no overflow','disabled events','bounded event grid','overnight and zone filters','partial JSON export','offline banner','install help','offscreen feeds released','no runtime errors']});
  await context.close();
 }
 await browser.close();fs.writeFileSync(`${output}/results-${useWebkit?'webkit':'chromium'}.json`,JSON.stringify(results,null,2));console.log(JSON.stringify(results,null,2));
})().catch(e=>{console.error(e);process.exit(1)});

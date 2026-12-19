// Run with PLAYWRIGHT_MODULE pointing to an existing Playwright installation.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
const require = createRequire(import.meta.url);
const ts = require('typescript');
const webpack = require('next/dist/compiled/webpack/webpack');
webpack.init();
const {chromium, webkit} = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const work = fs.mkdtempSync(path.join(os.tmpdir(), 'edge-live-lifecycle-'));
const connections = new Set();
const sockets = new Set();
let opened = 0;
let closed = 0;
const server = http.createServer((req, res) => {
  if (req.url.startsWith('/api/streams/')) {
    opened++;
    connections.add(res);
    res.on('close', () => { connections.delete(res); closed++; });
    res.writeHead(200, {'Content-Type':'video/mp4', 'Cache-Control':'no-store'});
    res.flushHeaders();
  } else if (req.url === '/bundle.js') {
    res.setHeader('Content-Type', 'application/javascript');
    res.end(fs.readFileSync(path.join(work, 'bundle.js')));
  } else {
    res.setHeader('Content-Type', 'text/html');
    res.end('<html><body><div id="fixture" style="margin-top:3000px;height:300px;width:400px"></div><script src="/bundle.js"></script></body></html>');
  }
});
server.on('connection', socket => { sockets.add(socket); socket.on('close', () => sockets.delete(socket)); });
try {
  for (const [input, output] of [['components/live-player.tsx','player.js'],['lib/live-stream-url.ts','url.js'],['lib/release-video.ts','release.js']]) {
    const source = fs.readFileSync(path.join(root, input), 'utf8').replace('@/lib/live-stream-url','./url.js').replace('@/lib/release-video','./release.js');
    fs.writeFileSync(path.join(work, output), ts.transpileModule(source, {compilerOptions:{jsx:ts.JsxEmit.ReactJSX, target:ts.ScriptTarget.ES2022, module:ts.ModuleKind.ESNext}}).outputText);
  }
  fs.writeFileSync(path.join(work,'entry.js'), `import React from 'react';import {createRoot} from 'react-dom/client';import {LivePlayer} from './player.js';const root=createRoot(document.getElementById('fixture'));window.renderPlayer=(props={})=>root.render(React.createElement(React.StrictMode,null,React.createElement(LivePlayer,{cameraId:'camera_1',stream:'camera_1_low',title:'Test',...props})));window.unmountPlayer=()=>root.render(null);window.renderPlayer();`);
  await new Promise((resolve,reject) => webpack.webpack({mode:'development',devtool:false,entry:path.join(work,'entry.js'),output:{path:work,filename:'bundle.js'},resolve:{modules:[path.join(root,'node_modules'),'node_modules']},optimization:{minimize:false}},(error,stats)=>error||stats.hasErrors()?reject(error||new Error(stats.toString())):resolve()));
  await new Promise(resolve => server.listen(0,'127.0.0.1',resolve));
  const origin = `http://127.0.0.1:${server.address().port}`;
  const eventually = async (count) => {
    const end = Date.now()+8000;
    while (connections.size !== count && Date.now()<end) await new Promise(resolve=>setTimeout(resolve,40));
    assert.equal(connections.size,count,'active upstream consumers');
  };
  for (const [name,engine] of [['chromium',chromium],['webkit',webkit]]) {
    const browser = await engine.launch({headless:true,...(name==='chromium'&&process.env.CHROME_EXECUTABLE?{executablePath:process.env.CHROME_EXECUTABLE}:{})});
    try {
      const page = await browser.newPage({viewport:{width:700,height:700}});
      const errors=[];
      page.on('pageerror', error=>errors.push(error.message));
      const before = opened;
      await page.goto(origin);
      await page.waitForFunction(()=>window.renderPlayer);
      await page.waitForTimeout(300);
      assert.equal(opened,before,'initial offscreen tile must not connect');
      await page.evaluate(()=>document.getElementById('fixture').scrollIntoView());
      await page.waitForFunction(()=>document.querySelector('video[src]'));
      await eventually(1);
      await page.evaluate(()=>window.renderPlayer({paused:true}));
      await eventually(0);
      await page.evaluate(()=>window.renderPlayer());
      await eventually(1);
      await page.evaluate(()=>{Object.defineProperty(document,'visibilityState',{configurable:true,get:()=> 'hidden'});document.dispatchEvent(new Event('visibilitychange'));});
      await eventually(0);
      await page.evaluate(()=>{Object.defineProperty(document,'visibilityState',{configurable:true,get:()=> 'visible'});document.dispatchEvent(new Event('visibilitychange'));});
      await eventually(1);
      await page.evaluate(()=>window.renderPlayer({revision:1}));
      await page.waitForFunction(()=>document.querySelector('video')?.src.includes('rev=1'));
      await eventually(1);
      await page.evaluate(()=>window.scrollTo(0,0));
      await eventually(0);
      await page.evaluate(()=>document.getElementById('fixture').scrollIntoView());
      await eventually(1);
      await page.evaluate(()=>window.unmountPlayer());
      await eventually(0);
      assert.deepEqual(errors,[]);
      console.log(`${name} PASS initial offscreen=0, visible=1, paused/hidden/offscreen/unmounted=0, resume=1, source change and StrictMode replay recover`);
    } finally { await browser.close(); }
  }
  assert.equal(opened,closed);
  console.log(`All ${opened} test media connections closed`);
} finally {
  for(const connection of connections) connection.destroy();
  for(const socket of sockets) socket.destroy();
  server.close();
  fs.rmSync(work,{recursive:true,force:true});
}

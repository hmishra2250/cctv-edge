// Tests execute the actual server module with a mocked gateway. No camera access.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {createRequire} from 'node:module';
const require = createRequire(import.meta.url);
const ts = require('typescript');
const source = ts.transpileModule(fs.readFileSync(new URL('../lib/live-streams.ts', import.meta.url), 'utf8'), {
  compilerOptions: {module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022},
}).outputText;
const cameras = Array.from({length:128}, (_,i)=>({id:`test_${i}`,name:`Camera ${i}`,channel:i+1,location:'Fixture'}));

function fixture({audio=true, highOnly=false, unavailable=false, failRegistration=false}={}) {
  const state={active:0,peak:0,opened:0,cancelled:0,reads:0,writes:[], failRegistration};
  const env={GO2RTC_INTERNAL_URL:'http://fixture.invalid',CAMERAS_FILE:'configured',LIVE_AUDIO_DISCOVERY:'true'};
  const exports={};
  const readers=new Map();
  const fetch=async (address, options={})=>{
    const url=new URL(address);
    assert.equal(url.origin,'http://fixture.invalid');
    const stream=url.searchParams.get('src');
    if (options.method) {
      state.writes.push({name:url.searchParams.get('name'),sources:url.searchParams.getAll('src')});
      return {ok:!state.failRegistration,status:state.failRegistration?503:200};
    }
    if (url.pathname==='/api/stream.mp4') {
      state.opened++;state.active++;state.peak=Math.max(state.peak,state.active);
      let closed=false;
      const close=()=>{if(!closed){closed=true;state.active--;state.cancelled++;}};
      options.signal.addEventListener('abort',close,{once:true});
      return {body:{cancel:async()=>close()}};
    }
    assert.equal(url.pathname,'/api/streams');
    state.reads++;
    readers.set(stream,(readers.get(stream)||0)+1);
    const secondRead=readers.get(stream)>1;
    const medias=secondRead&&!unavailable?['video, recvonly, H264/90000',...(audio&&(!highOnly||stream.endsWith('_high_src'))?['audio, recvonly, AAC/48000']:[])]:[];
    return {ok:true,json:async()=>({producers:[{medias}]})};
  };
  const context=vm.createContext({exports,process:{env},fetch,URLSearchParams,AbortController,AbortSignal,
    // Accelerate waits, retaining asynchronous worker scheduling.
    setTimeout:(callback)=>setTimeout(callback,1)});
  vm.runInContext(source,context);
  return {state,env,module:exports};
}

{
 const f=fixture();
 const [first,concurrent]=await Promise.all([f.module.provisionLiveStreams(cameras),f.module.provisionLiveStreams(cameras)]);
 assert.equal(first.length,128);assert.equal(concurrent.length,128);
 assert.equal(f.state.opened,128);assert.equal(f.state.peak,4);
 assert.equal(f.state.active,0);assert.equal(f.state.cancelled,128);
 assert(first.every(c=>c.audio.live&&c.audio.source==='low'&&c.audio.codec==='AAC'));
 assert.equal(f.state.writes.length,256);
 const reads=f.state.reads;
 await f.module.provisionLiveStreams(cameras);
 assert.equal(f.state.reads,reads);
 f.env.LIVE_AUDIO_DISCOVERY='false';
 const disabled=await f.module.provisionLiveStreams(cameras);
 assert(disabled.every(c=>c.audio.live===false));
 assert.equal(f.state.reads,reads);
 assert(f.state.writes.slice(-256).every(w=>w.sources.length===1&&!w.sources[0].includes('#audio=')));
 console.log('128 cameras: peak 4 consumers, coalesced callers, all consumers released, cached discovery and video-only toggle passed');
}
{
 const f=fixture({audio:false});
 const result=await f.module.provisionLiveStreams(cameras);
 assert(result.every(c=>c.audio.live===false));
 assert.equal(f.state.opened,256);assert.equal(f.state.peak,4);
 assert.equal(f.state.active,0);assert.equal(f.state.cancelled,256);
 console.log('No microphone: low and high fallback stay within four consumers');
}
{
 const f=fixture();f.env.LIVE_AUDIO_DISCOVERY='false';
 await f.module.provisionLiveStreams(cameras);
 assert.equal(f.state.opened,0);assert.equal(f.state.reads,0);
 assert.equal(f.state.writes.length,256);
 f.env.GATEWAY_READ_ONLY='true';
 await f.module.provisionLiveStreams(cameras);
 assert.equal(f.state.writes.length,256);
 console.log('Video-only and read-only installs open zero discovery consumers');
}
{
 const f=fixture({failRegistration:true});
 await assert.rejects(f.module.provisionLiveStreams(cameras.slice(0,5)),/go2rtc rejected test_0_low \(503\)/);
 assert.equal(f.state.active,0);
 f.state.failRegistration=false;
 const result=await f.module.provisionLiveStreams(cameras.slice(0,5));
 assert.equal(result.length,5);
 assert(result.every(c=>c.audio.live));
 console.log('Registration failure releases provisioning for a successful retry');
}

{
 const f=fixture({highOnly:true});
 const result=await f.module.provisionLiveStreams(cameras.slice(0,8));
 assert(result.every(c=>c.audio.live&&c.audio.source==='high'));
 assert.equal(f.state.opened,16);assert.equal(f.state.active,0);
 assert.equal(f.state.peak,4);
 assert(f.state.writes.every(w=>w.sources[1].includes('_high_src#audio=opus')));
 console.log('Microphone on main profile: high audio source retained for both browser aliases');
}

{
 const f=fixture();
 f.env.LIVE_H264_LOW_COPY='test_1, test_2';
 await f.module.provisionLiveStreams(cameras.slice(0,3));
 const video=id=>f.state.writes.find(w=>w.name===id).sources[0];
 assert.equal(video('test_1_low'),'rtsp://127.0.0.1:8554/test_1_low_src?video=h264#media=video');
 assert.equal(video('test_2_low'),'rtsp://127.0.0.1:8554/test_2_low_src?video=h264#media=video');
 assert.equal(video('test_0_low'),'ffmpeg:test_0_low_src#video=h264');
 assert.equal(video('test_1_high'),'ffmpeg:test_1_high_src#video=h264#width=1280');
 assert.ok(f.state.writes.find(w=>w.name==='test_1_low').sources[1].includes('#audio=opus'));
 console.log('Direct video preserves the separate audio source and existing high-quality path');
}

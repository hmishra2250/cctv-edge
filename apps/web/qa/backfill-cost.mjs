// Count logical file checks in the real module. The file system is simulated.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {createRequire} from 'node:module';
const require=createRequire(import.meta.url);
const ts=require('typescript');
const source=ts.transpileModule(fs.readFileSync(new URL('../lib/backfill.ts',import.meta.url),'utf8'),{
  compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,esModuleInterop:true},
}).outputText;
const start=1735689600;
const days=Array.from({length:30},(_,day)=>Array.from({length:200},(_,index)=>({
  camera:'entrance',label:'person',id:'event-'+day+'-'+index,startTime:start+day*86400+index*60,score:.9,
})));
const media=days.flat().map(event=>event.id);
let checks=0;
const fixture={
 mkdir:async()=>{},
 readdir:async dir=>dir.endsWith('/media')?media:days.map((_,i)=>i+'.events.json'),
 readFile:async file=>JSON.stringify(days[Number(file.split('/').pop().split('.')[0])]),
 access:async()=>{checks++;},
};
const api={};
vm.runInNewContext(source,{exports:api,process:{env:{BACKFILL_QUEUE_DIR:'/fixture'}},
 require:name=>name==='node:fs/promises'?fixture:require(name)});
const all=await api.listBackfillEvents();
assert.equal(all.length,6000);
assert.equal(checks,12000);
checks=0;
const after=start+10*86400,before=after+86400;
const oneDay=await api.listBackfillEvents({after,before});
assert.deepEqual(oneDay,all.filter(event=>event.startTime>=after&&event.startTime<before));
assert.equal(checks,400);
checks=0;
assert.equal((await api.listBackfillEvents({checkMedia:false})).length,6000);
assert.equal(checks,0);
console.log('30-day fixture, 6,000 events. Evidence checks: 12,000 for all, 400 for a day, 0 for suggestions.');

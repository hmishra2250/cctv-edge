#!/usr/bin/env python3
import datetime,json,os,pathlib,shutil,subprocess,time
from helpers import archive_check, decode_threads, detector, decoder, decoder_errors, decoder_ok, FIELDS, camera_specs, motion_command, options, snapshot, steady_checks, encoder, fixture_command
root=pathlib.Path(os.environ['FRIGATE_SMOKE_ROOT'])
name=os.environ['FRIGATE_SMOKE_CONTAINER']
image='ghcr.io/blakeblackshear/frigate:0.17.2'
count,quota,repeats=options(os.environ)
mode=decoder(os.environ)
threads=decode_threads(os.environ)
device=detector(os.environ)
encoding=encoder(os.environ)
specs=camera_specs(count)
camera_ids=[spec['id'] for spec in specs]
cpus=sorted(os.sched_getaffinity(0))
model=pathlib.Path(os.environ['FRIGATE_SMOKE_MODEL'])
(root/'smoke/media/manual-event-smoke.mp4').unlink(missing_ok=True)
capture=root/'smoke/capture.jsonl'
capture.write_text('')
results={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'synthetic_only':True,'model':'yolov9-t-320.onnx','image':image,'decode':mode,'fixture_encoder':encoding,'detector_device':device,'profile':mode+' mixed H264/HEVC detection, H264 1920x1080 main record','cpu_quota_cores':quota,'affinity':cpus,'sample_count':repeats,'camera_count':count,'camera_inputs':{spec['id']:{key:spec[key] for key in ('codec','detect','record')} for spec in specs},'capture_file':'smoke/capture.jsonl','capture_complete':False}
def command(args,timeout=20):
 return subprocess.run(args,capture_output=True,text=True,timeout=timeout)
def request(path,body=None):
 script='import urllib.request,json; req=urllib.request.Request('+repr('http://127.0.0.1:5000'+path)+',data='+repr(None if body is None else json.dumps(body).encode())+',headers={"Content-Type":"application/json"}); r=urllib.request.urlopen(req,timeout=8); b=r.read(); print(json.dumps({"status":r.status,"body":b.decode() if "json" in r.headers.get("Content-Type","") else b.decode()[:100]}))'
 response=command(['docker','exec',name,'python3','-c',script],timeout=12)
 if response.returncode: raise RuntimeError(response.stderr[-500:])
 return json.loads(response.stdout)
created=False
samples=[]
try:
 high=command(fixture_command(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-threads','1','-init_hw_device','vaapi=va:/dev/dri/renderD128','-filter_hw_device','va','-f','lavfi','-i','testsrc2=size=1920x1080:rate=15','-t','6','-vf','format=nv12,hwupload','-c:v','h264_vaapi','-qp','26','-an','-y',str(root/'synthetic-high.mp4')], 'h264', encoding),timeout=120)
 if high.returncode:raise RuntimeError('Synthetic main generation failed '+high.stderr[-500:])
 if count==2:
  motion=command(fixture_command(['ffmpeg','-v','error','-y','-threads','1','-filter_complex_threads','1','-vaapi_device','/dev/dri/renderD128','-f','lavfi','-i','color=c=black:s=640x360:r=15:d=20','-f','lavfi','-i','color=c=white:s=32x32:r=15:d=20','-filter_complex',"[0:v][1:v]overlay=x='40+mod(t*40,500)':y=160:enable='gte(t,5)',format=nv12,hwupload",'-c:v','h264_vaapi','-b:v','300k','-t','20','-an',str(root/'synthetic-motion-h264.mp4')], 'h264', encoding),timeout=120)
  if motion.returncode:raise RuntimeError('Synthetic motion generation failed '+motion.stderr[-500:])
  hevc=command(fixture_command(['ffmpeg','-v','error','-y','-threads','1','-filter_threads','1','-vaapi_device','/dev/dri/renderD128','-i',str(root/'synthetic-motion-h264.mp4'),'-vf','format=nv12,hwupload','-c:v','hevc_vaapi','-profile:v','main','-b:v','300k','-an',str(root/'synthetic-motion-hevc.mp4')], 'hevc', encoding),timeout=120)
  if hevc.returncode:raise RuntimeError('Synthetic HEVC generation failed '+hevc.stderr[-500:])
 else:
  for index,spec in enumerate(specs):
   detection=root/spec['detect'];detection.parent.mkdir(parents=True,exist_ok=True)
   shutil.copyfile(root/'synthetic-high.mp4',root/spec['record'])
   fixture=command(fixture_command(motion_command(detection,spec['codec'],index),spec['codec'],encoding),timeout=120)
   if fixture.returncode:raise RuntimeError('Independent synthetic fixture generation failed '+fixture.stderr[-500:])
 args=['docker','run','--pull=never','-d','--name',name,'--network','none','--runtime','runc','--env','NVIDIA_VISIBLE_DEVICES=void','--env','CUDA_VISIBLE_DEVICES=','--memory','3g','--cpu-period','20000','--cpu-quota',str(int(20000*quota)),'--cpuset-cpus',','.join(map(str,cpus)),'--shm-size','256m',
 *(['--device','/dev/dri/renderD128'] if device=='GPU' or mode=='vaapi' else []),'--mount',f'type=bind,src={root}/smoke/config,dst=/config',
 '--mount',f'type=bind,src={root}/smoke/media,dst=/media/frigate',
 '--mount',f'type=bind,src={root},dst=/synthetic,readonly',
 '--mount',f'type=bind,src={model},dst=/models/yolov9-t-320.onnx,readonly',image]
 started=command(args,timeout=30)
 if started.returncode: raise RuntimeError(started.stderr)
 created=True
 print('Synthetic isolated Frigate container started',flush=True)
 deadline=time.monotonic()+100
 ready=False
 while time.monotonic()<deadline:
  try:
   version=request('/api/version')
   results['api_version']=version;ready=True;break
  except Exception:
   time.sleep(3)
 if not ready: raise RuntimeError('Frigate API did not become ready in 100 seconds')
 print('Frigate API ready',flush=True)
 for sample in range(repeats):
  time.sleep(8)
  data=json.loads(request('/api/stats')['body'])
  filtered=snapshot(data,camera_ids)
  with capture.open('a') as stream:stream.write(json.dumps(filtered,allow_nan=False,separators=(',',':'))+'\n')
  camera=data.get('cameras',{}).get('synthetic',{})
  sample_data={'camera':{key:camera.get(key) for key in ['camera_fps','process_fps','skipped_fps','detection_fps']},
    'detectors':{key:{k:value.get(k) for k in ['inference_speed','detection_start']} for key,value in data.get('detectors',{}).items()}}
  sample_data['other_cameras']={camera_id:{key:data.get('cameras',{}).get(camera_id,{}).get(key) for key in FIELDS} for camera_id in camera_ids[1:]}
  samples.append(sample_data);print(json.dumps(sample_data),flush=True)
 results['samples']=samples
 results['capture_complete']=True
 # Record effective decode modes without collecting complete process arguments.
 probe_modes='''
import json, pathlib
by_path={}
for p in pathlib.Path('/proc').glob('[0-9]*/cmdline'):
 try: args=p.read_bytes().decode(errors='replace').split('\\0')
 except OSError: continue
 if not args or pathlib.Path(args[0]).name != 'ffmpeg' or 'rawvideo' not in args: continue
 for arg in args:
  if arg.startswith('/synthetic/') and arg.endswith('.mp4'):
   before=args[:args.index('-i')] if '-i' in args else []
   flags=[before[i+1] for i,v in enumerate(before[:-1]) if v=='-threads']
   by_path[arg]=[args[args.index('-hwaccel')+1] if '-hwaccel' in args else 'software',flags[-1] if flags else 'auto']
print(json.dumps(by_path))
'''
 modes=command(['docker','exec',name,'python3','-c',probe_modes])
 paths=json.loads(modes.stdout) if modes.returncode==0 else {}
 results['decode_threads']=threads
 results['active_decoders']={spec['id']:paths.get('/synthetic/'+spec['detect'],[None,None])[0] for spec in specs}
 results['active_input_threads']={spec['id']:paths.get('/synthetic/'+spec['detect'],[None,None])[1] for spec in specs}
 events={}
 for camera_id in camera_ids:
  response=request('/api/events/'+camera_id+'/person/create',{'duration':5,'include_recording':True,'score':1.0})
  if camera_id=='synthetic':results['manual_event_create']=response
  events[camera_id]=json.loads(response['body']).get('event_id')
 time.sleep(22)
 results['archive_checks']={}
 for camera_id,event_id in events.items():
  if not event_id:continue
  event_response=request('/api/events/'+event_id)
  event=json.loads(event_response['body'])
  filename='manual-event-smoke.mp4' if camera_id=='synthetic' else camera_id+'-event-smoke.mp4'
  path=root/'smoke/media'/filename
  path.unlink(missing_ok=True)
  clip_script='import urllib.request,json,pathlib; r=urllib.request.urlopen('+repr('http://127.0.0.1:5000/api/events/'+event_id+'/clip.mp4')+',timeout=12); b=r.read();pathlib.Path('+repr('/media/frigate/'+filename)+').write_bytes(b);print(json.dumps({"status":r.status,"bytes":len(b),"content_type":r.headers.get("Content-Type")}))'
  clip=command(['docker','exec',name,'python3','-c',clip_script],timeout=15)
  info=json.loads(clip.stdout) if clip.returncode==0 else {'error':clip.stderr[-500:]}
  probe=command(['ffprobe','-v','error','-threads','1','-read_intervals','%+#8','-count_frames','-select_streams','v:0','-show_entries','stream=codec_name,width,height,nb_read_frames','-of','json',str(path)])
  metadata=json.loads(probe.stdout) if probe.returncode==0 else {'error':probe.stderr}
  results['archive_checks'][camera_id]=archive_check(camera_id,count,event,info,metadata)
  if camera_id=='synthetic':
   results['manual_event']=event_response
   results['manual_event_clip']=info
   results['manual_event_clip_probe']=metadata
 results['checks']={
  'frames_processed':any((s['camera'].get('process_fps') or 0)>0 for s in samples),
  'detector_requests':any((s['camera'].get('detection_fps') or 0)>0 for s in samples),
  'detector_inference':any((d.get('inference_speed') or 0)>0 for s in samples for d in s['detectors'].values()),
  'mixed_hevc_frames':count==1 or any((s['other_cameras']['synthetic_hevc'].get('process_fps') or 0)>0 for s in samples),
  'mixed_hevc_detector_requests':count==1 or any((s['other_cameras']['synthetic_hevc'].get('detection_fps') or 0)>0 for s in samples),
  'manual_event_created':all(events.values()),
  'requested_input_threads':threads=='auto' or all(v==threads for v in results['active_input_threads'].values()),
  'requested_decoder':all(value==mode for value in results['active_decoders'].values()),
  'all_archives':all(results['archive_checks'].get(key,{}).get('ok') for key in camera_ids),
  'clip_served':results.get('manual_event_clip',{}).get('status')==200,
  'clip_main_resolution':any(stream.get('width')==1920 and stream.get('height')==1080 for stream in results.get('manual_event_clip_probe',{}).get('streams',[]))}
 if count==1:
  results['checks'].pop('mixed_hevc_frames')
  results['checks'].pop('mixed_hevc_detector_requests')
 # Throughput and detector execution must coincide after startup.
 results['checks'].update(steady_checks(samples,camera_ids))
 logs=command(['docker','logs',name])
 log=logs.stdout+logs.stderr
 (root/'smoke/frigate.log').write_text(log)
 results['decoder_errors']=decoder_errors(log,camera_ids)
 results['checks']['logs_available']=logs.returncode==0 and bool(log.strip())
 results['checks']['decoder_healthy']=decoder_ok(results['decoder_errors'])
 results['complete']=all(results['checks'].values())
 if not results['complete']:results['error']='One or more synthetic smoke checks failed'
except Exception as error:
 results['error']=str(error)
 print('Synthetic test error '+str(error),flush=True)
finally:
 if not results['capture_complete']:
  with capture.open('a') as stream:stream.write('{"error":"capture_interrupted"}\n')
 if created:
  try:
   if 'decoder_errors' not in results:
    logs=command(['docker','logs',name])
    (root/'smoke/frigate.log').write_text(logs.stdout+logs.stderr)
   inspect=command(['docker','inspect','-f','{{json .State}}',name])
   results['container_state']=json.loads(inspect.stdout) if inspect.returncode==0 else {'unavailable':True}
  except (OSError,ValueError,subprocess.TimeoutExpired):
   results['container_state']={'unavailable':True}
  for action,timeout in ((['stop','--time','15'],25),(['rm','--force'],15)):
   try:
    stopped=command(['docker',*action,name],timeout=timeout).returncode==0
   except (OSError,subprocess.TimeoutExpired):
    stopped=False
   if not stopped:
    results['complete']=False
    results.setdefault('cleanup_errors',[]).append(action[0])
 (root/'smoke/results.json').write_text(json.dumps(results,indent=2))
 print(json.dumps(results,indent=2),flush=True)

raise SystemExit(0 if results.get('complete') else 1)

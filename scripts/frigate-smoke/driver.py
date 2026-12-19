#!/usr/bin/env python3
import datetime,json,os,pathlib,subprocess,time
root=pathlib.Path(os.environ['FRIGATE_SMOKE_ROOT'])
name=os.environ['FRIGATE_SMOKE_CONTAINER']
image='ghcr.io/blakeblackshear/frigate:0.17.2'
quota=float(os.environ.get('FRIGATE_SMOKE_CORES','0.5'))
repeats=int(os.environ.get('FRIGATE_SMOKE_SAMPLES','3'))
if quota not in (0.5,1,2) or not 3 <= repeats <= 10:
 raise ValueError('Use 0.5, 1 or 2 CPU cores and 3 to 10 samples')
cpus=sorted(os.sched_getaffinity(0))
model=pathlib.Path(os.environ['FRIGATE_SMOKE_MODEL'])
(root/'smoke/media/manual-event-smoke.mp4').unlink(missing_ok=True)
results={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'synthetic_only':True,'model':'yolov9-t-320.onnx','image':image,'profile':'Per-camera VAAPI mixed H264/HEVC detection, H264 1920x1080 main record','cpu_quota_cores':quota,'affinity':cpus,'sample_count':repeats}
def command(args,timeout=20):
 return subprocess.run(args,capture_output=True,text=True,timeout=timeout)
def request(path,body=None):
 script='import urllib.request,json; req=urllib.request.Request('+repr('http://127.0.0.1:5000'+path)+',data='+repr(None if body is None else json.dumps(body).encode())+',headers={"Content-Type":"application/json"}); r=urllib.request.urlopen(req,timeout=8); b=r.read(); print(json.dumps({"status":r.status,"body":b.decode() if "json" in r.headers.get("Content-Type","") else b.decode()[:100]}))'
 response=command(['docker','exec',name,'python3','-c',script],timeout=12)
 if response.returncode: raise RuntimeError(response.stderr[-500:])
 return json.loads(response.stdout)
created=False
try:
 high=command(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-threads','1','-init_hw_device','vaapi=va:/dev/dri/renderD128','-filter_hw_device','va','-f','lavfi','-i','testsrc2=size=1920x1080:rate=15','-t','6','-vf','format=nv12,hwupload','-c:v','h264_vaapi','-qp','26','-an','-y',str(root/'synthetic-high.mp4')],timeout=30)
 if high.returncode:raise RuntimeError('Synthetic main generation failed '+high.stderr[-500:])
 motion=command(['ffmpeg','-v','error','-y','-threads','1','-filter_complex_threads','1','-vaapi_device','/dev/dri/renderD128','-f','lavfi','-i','color=c=black:s=640x360:r=15:d=20','-f','lavfi','-i','color=c=white:s=32x32:r=15:d=20','-filter_complex',"[0:v][1:v]overlay=x='40+mod(t*40,500)':y=160:enable='gte(t,5)',format=nv12,hwupload",'-c:v','h264_vaapi','-b:v','300k','-t','20','-an',str(root/'synthetic-motion-h264.mp4')],timeout=30)
 if motion.returncode:raise RuntimeError('Synthetic motion generation failed '+motion.stderr[-500:])
 hevc=command(['ffmpeg','-v','error','-y','-threads','1','-filter_threads','1','-vaapi_device','/dev/dri/renderD128','-i',str(root/'synthetic-motion-h264.mp4'),'-vf','format=nv12,hwupload','-c:v','hevc_vaapi','-profile:v','main','-b:v','300k','-an',str(root/'synthetic-motion-hevc.mp4')],timeout=30)
 if hevc.returncode:raise RuntimeError('Synthetic HEVC generation failed '+hevc.stderr[-500:])
 args=['docker','run','--pull=never','-d','--name',name,'--network','none','--runtime','runc','--env','NVIDIA_VISIBLE_DEVICES=void','--env','CUDA_VISIBLE_DEVICES=','--memory','3g','--cpu-period','20000','--cpu-quota',str(int(20000*quota)),'--cpuset-cpus',','.join(map(str,cpus)),'--shm-size','256m',
 '--device','/dev/dri/renderD128','--mount',f'type=bind,src={root}/smoke/config,dst=/config',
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
 samples=[]
 for sample in range(repeats):
  time.sleep(8)
  data=json.loads(request('/api/stats')['body'])
  camera=data.get('cameras',{}).get('synthetic',{})
  sample_data={'camera':{key:camera.get(key) for key in ['camera_fps','process_fps','skipped_fps','detection_fps']},
    'detectors':{key:{k:value.get(k) for k in ['inference_speed','detection_start']} for key,value in data.get('detectors',{}).items()}}
  sample_data['other_cameras']={name:{key:data.get('cameras',{}).get(name,{}).get(key) for key in ['camera_fps','process_fps','skipped_fps','detection_fps']} for name in ['synthetic_hevc']}
  samples.append(sample_data);print(json.dumps(sample_data),flush=True)
 results['samples']=samples
 event_response=request('/api/events/synthetic/person/create',{'duration':5,'include_recording':True,'score':1.0})
 results['manual_event_create']=event_response
 event=json.loads(event_response['body']);event_id=event.get('event_id')
 time.sleep(22)
 if event_id:
  results['manual_event']=request('/api/events/'+event_id)
  clip_script='import urllib.request,json,pathlib; r=urllib.request.urlopen('+repr('http://127.0.0.1:5000/api/events/'+event_id+'/clip.mp4')+',timeout=12); b=r.read();pathlib.Path("/media/frigate/manual-event-smoke.mp4").write_bytes(b);print(json.dumps({"status":r.status,"bytes":len(b),"content_type":r.headers.get("Content-Type")}))'
  clip=command(['docker','exec',name,'python3','-c',clip_script],timeout=15)
  results['manual_event_clip']=json.loads(clip.stdout) if clip.returncode==0 else {'error':clip.stderr[-500:]}
 if (root/'smoke/media/manual-event-smoke.mp4').exists():
  probe=command(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name,width,height','-of','json',str(root/'smoke/media/manual-event-smoke.mp4')])
  results['manual_event_clip_probe']=json.loads(probe.stdout) if probe.returncode==0 else {'error':probe.stderr}
 results['checks']={
  'frames_processed':any((s['camera'].get('process_fps') or 0)>0 for s in samples),
  'detector_requests':any((s['camera'].get('detection_fps') or 0)>0 for s in samples),
  'detector_inference':any((d.get('inference_speed') or 0)>0 for s in samples for d in s['detectors'].values()),
  'mixed_hevc_frames':any((s['other_cameras']['synthetic_hevc'].get('process_fps') or 0)>0 for s in samples),
  'mixed_hevc_detector_requests':any((s['other_cameras']['synthetic_hevc'].get('detection_fps') or 0)>0 for s in samples),
  'manual_event_created':event_response.get('status')==200,
  'clip_served':results.get('manual_event_clip',{}).get('status')==200,
  'clip_main_resolution':any(stream.get('width')==1920 and stream.get('height')==1080 for stream in results.get('manual_event_clip_probe',{}).get('streams',[]))}
 # Throughput and detector execution must coincide after startup.
 final = samples[-3:]
 for key in ('synthetic', 'synthetic_hevc'):
  frames = [s['camera'] if key == 'synthetic' else s['other_cameras'][key] for s in final]
  results['checks'][key + '_steady'] = all(
   (f['process_fps'] or 0)>=2.8 and f['skipped_fps']==0 for f in frames
  ) and any((f['detection_fps'] or 0)>0 for f in frames)
 results['complete']=all(results['checks'].values())
 if not results['complete']:results['error']='One or more synthetic smoke checks failed'
except Exception as error:
 results['error']=str(error)
 print('Synthetic test error '+str(error),flush=True)
finally:
 if created:
  logs=command(['docker','logs','--tail','150',name])
  (root/'smoke/frigate.log').write_text(logs.stdout+logs.stderr)
  inspect=command(['docker','inspect','-f','{{json .State}}',name])
  results['container_state']=json.loads(inspect.stdout) if inspect.returncode==0 else {'unavailable':True}
  command(['docker','stop','--time','15',name],timeout=25)
  command(['docker','rm',name])
 (root/'smoke/results.json').write_text(json.dumps(results,indent=2))
 print(json.dumps(results,indent=2),flush=True)

raise SystemExit(0 if results.get('complete') else 1)

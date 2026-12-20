#!/usr/bin/env python3
import argparse,datetime,json,os,pathlib,signal,subprocess,time,shutil
parser=argparse.ArgumentParser()
parser.add_argument('--phase',required=True)
parser.add_argument('--timeout',type=float,default=1200)
parser.add_argument('--container')
parser.add_argument('command',nargs=argparse.REMAINDER)
args=parser.parse_args()
root=pathlib.Path(os.environ['FRIGATE_SMOKE_ROOT'])
last=root/'last-phase-finished'
monitor=root/'phase-monitor.jsonl'
def status():
 try:
  cpu=int(pathlib.Path(os.environ['FRIGATE_SMOKE_SENSOR']).read_text())
  ac=(os.environ['FRIGATE_SMOKE_AC']=='desktop-mains' or pathlib.Path(os.environ['FRIGATE_SMOKE_AC']).read_text().strip()=='1')
  return cpu,ac
 except (OSError,ValueError):return None,False
cool_since=None
while True:
 cpu,ac=status()
 previous=float(last.read_text()) if last.exists() else 0
 if ac and cpu is not None and cpu<78000:
  if cool_since is None:cool_since=time.monotonic()
 else:cool_since=None
 if cool_since is not None and time.monotonic()-cool_since>=30 and time.time()-previous>=120:break
 time.sleep(3)
command=args.command[1:] if args.command and args.command[0]=='--' else args.command
output=root/(args.phase+'-output.log')
started=time.monotonic()
reason=None
cleanup_errors=[]
interrupted=False
def stop_request(signum,frame):
 global interrupted
 interrupted=True
signal.signal(signal.SIGTERM,stop_request)
signal.signal(signal.SIGINT,stop_request)
with output.open('w') as log:
 process=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
 while process.poll() is None:
  tick=time.monotonic()
  cpu,ac=status()
  row={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'phase':args.phase,'cpu_C':None if cpu is None else cpu/1000,'ac':ac,'power_verified':os.environ['FRIGATE_SMOKE_AC']!='desktop-mains'}
  with monitor.open('a') as stream:stream.write(json.dumps(row)+'\n')
  print(json.dumps(row),flush=True)
  disk_full=shutil.disk_usage(root).free<256*1024**2
  if disk_full or interrupted or cpu is None or cpu>=90000 or not ac or time.monotonic()-started>args.timeout:
   reason='scratch_space_limit' if disk_full else 'interrupted' if interrupted else 'telemetry_unavailable' if cpu is None else 'thermal_limit' if cpu>=90000 else 'AC_lost' if not ac else 'timeout'
   try:os.killpg(process.pid,signal.SIGTERM)
   except ProcessLookupError:pass
   if args.container:
    for action in (['kill'],['rm','--force']):
     try:
      done=subprocess.run(['docker',*action,args.container],capture_output=True,timeout=15)
      if done.returncode and b'No such container' not in done.stderr:
       cleanup_errors.append(action[0]+' failed')
     except (OSError,subprocess.TimeoutExpired) as error:
      cleanup_errors.append(action[0]+' '+type(error).__name__)
   try:process.wait(timeout=10)
   except subprocess.TimeoutExpired:
    try:os.killpg(process.pid,signal.SIGKILL)
    except ProcessLookupError:pass
    process.wait()
   break
  time.sleep(max(0,3-(time.monotonic()-tick)))
last.write_text(str(time.time()))
result={'phase':args.phase,'returncode':process.returncode,'power_verified':os.environ['FRIGATE_SMOKE_AC']!='desktop-mains','reason':reason,'elapsed_seconds':round(time.monotonic()-started,2)}
if cleanup_errors:result['cleanup_errors']=cleanup_errors
(root/(args.phase+'-phase-result.json')).write_text(json.dumps(result,indent=2))
print(json.dumps(result),flush=True)
print(output.read_text()[-6000:],flush=True)
raise SystemExit(75 if reason else process.returncode)

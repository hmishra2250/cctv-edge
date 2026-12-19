import datetime,json,re,subprocess,time
from pathlib import Path
import tempfile
workspace = tempfile.TemporaryDirectory()
root = Path(workspace.name)
for level,size in [('low','640x360'),('high','1920x1080')]:
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-threads','1',
        '-init_hw_device','vaapi=va:/dev/dri/renderD128','-filter_hw_device','va',
        '-f','lavfi','-i',f'testsrc2=size={size}:rate=15','-t','6',
        '-vf','format=nv12,hwupload','-c:v','h264_vaapi','-qp','26','-an','-y',str(root/f'synthetic-{level}.mp4')],
        capture_output=True,text=True,timeout=30,check=True)
rows=[]
for repetition in [1,2]:
    for count in [2,4,8,16]:
        for level in ['low','high']:
            started=time.monotonic()
            processes=[]
            for index in range(count):
                processes.append(subprocess.Popen(['/usr/bin/time','-f','RESOURCE %U %S %M',
                    'ffmpeg','-hide_banner','-loglevel','error','-nostdin','-threads','1',
                    '-hwaccel','vaapi','-hwaccel_device','/dev/dri/renderD128','-hwaccel_output_format','vaapi',
                    '-re','-i',str(root/f'synthetic-{level}.mp4'),'-t','4','-an','-filter_threads','1',
                    '-vf','scale_vaapi=w=640:h=360,hwdownload,format=nv12,fps=3','-f','null','-'],
                    stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True))
            metrics=[]
            for process in processes:
                try:
                    _,error=process.communicate(timeout=max(1,30-(time.monotonic()-started)))
                    resource=re.search(r'RESOURCE ([\d.]+) ([\d.]+) (\d+)',error)
                    entry={'returncode':process.returncode,'diagnostic_bytes':len(error)}
                    if resource:
                        entry.update(cpu_seconds=round(float(resource[1])+float(resource[2]),3),max_rss_kib=int(resource[3]))
                    metrics.append(entry)
                except subprocess.TimeoutExpired:
                    process.kill();process.communicate();metrics.append({'error':'timeout'})
            row={'repetition':repetition,'streams':count,'level':level,'wall_seconds':round(time.monotonic()-started,3),
                'cpu_seconds_sum':round(sum(m.get('cpu_seconds',0) for m in metrics),3),
                'max_rss_kib_sum':sum(m.get('max_rss_kib',0) for m in metrics),
                'successful_processes':sum(m.get('returncode')==0 for m in metrics),'processes':metrics}
            rows.append(row)
            (Path.cwd()/'synthetic-results.json').write_text(json.dumps({'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
                'source':'ffmpeg testsrc2 H264 VAAPI synthetic 15fps','output_size':'640x360','output_fps':3,
                'duration_seconds':4,'repetitions':2,'results':rows},indent=2))
            print(json.dumps({k:v for k,v in row.items() if k!='processes'}),flush=True)

#!/usr/bin/env python3
import json,time
started=time.monotonic()
def note(stage,**extra):print(json.dumps({'stage':stage,'elapsed_seconds':round(time.monotonic()-started,3),**extra}),flush=True)
note('import_begin')
import numpy as np
import openvino as ov
note('import_complete',version=ov.__version__)
core=ov.Core()
note('core_created')
note('devices',available=core.available_devices)
model=core.read_model('/models/yolov9-t-320.onnx')
note('model_read',inputs=[str(x.partial_shape) for x in model.inputs],outputs=[str(x.partial_shape) for x in model.outputs])
core.set_property('GPU',{'PERF_COUNT':'NO','PERFORMANCE_HINT':'LATENCY'})
note('gpu_compile_begin')
compiled=core.compile_model(model,'GPU')
note('gpu_compile_complete',execution_devices=compiled.get_property('EXECUTION_DEVICES'))
shape=compiled.inputs[0].get_shape()
data=np.zeros(shape,dtype=np.float32)
for i in range(3):
 tick=time.monotonic();out=compiled([data])
 assert all(np.isfinite(value).all() for value in out.values())
 note('gpu_inference',run=i+1,milliseconds=round((time.monotonic()-tick)*1000,3),output_shapes=[list(v.shape) for v in out.values()])
note('complete')

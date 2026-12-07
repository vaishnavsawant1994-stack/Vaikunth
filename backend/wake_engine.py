"""Optional trained ONNX wake detector. No downloads or network requests at inference time."""
from pathlib import Path
import io, wave
from fastapi import HTTPException
from backend.extra_speech import normalize_wav

def available(root:Path):
    from importlib.util import find_spec
    return (root/'wake'/'vaikunth.onnx').is_file() and find_spec('openwakeword') is not None

def detect(root:Path,data:bytes,threshold:float)->bool:
    if not available(root): raise HTTPException(409,'Install openWakeWord and an authorized trained Vaikunth ONNX model first.')
    try:
        import numpy as np
        from openwakeword.model import Model
        with wave.open(io.BytesIO(normalize_wav(data)),'rb') as w: pcm=np.frombuffer(w.readframes(w.getnframes()),dtype='<i2')
        model=Model(wakeword_models=[str(root/'wake'/'vaikunth.onnx')],inference_framework='onnx')
        for start in range(0,len(pcm)-1279,1280):
            scores=model.predict(pcm[start:start+1280]);
            if any(float(v)>=threshold for v in scores.values()):return True
        return False
    except HTTPException: raise
    except Exception: raise HTTPException(422,'Trained wake detection failed. Verify the model and local runtime assets.')

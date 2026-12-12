"""Local websocket bridge to Gemini Live. Audio-only; no tools, no keys in browser."""
import asyncio, hmac, os, re
from fastapi import WebSocket, WebSocketDisconnect
from backend import ai_setup

ORIGINS={'http://localhost:5173','http://127.0.0.1:5173','http://localhost:4173','http://127.0.0.1:4173','http://localhost:8000','http://127.0.0.1:8000'}

def key(): return os.getenv('GEMINI_API_KEY') or ai_setup.credential('google')

def allowed(socket):
    origin=socket.headers.get('origin')
    configured=os.getenv('VAIKUNTH_ALLOWED_ORIGIN')
    return socket.url.hostname in ('localhost','127.0.0.1','::1','testserver') and origin in (ORIGINS | ({configured} if configured else set()))

async def bridge(socket:WebSocket):
    from backend import voice
    if not allowed(socket): await socket.close(code=1008); return
    await socket.accept()
    runtime_token=os.getenv('VAIKUNTH_RUNTIME_TOKEN')
    if runtime_token:
        try:
            auth=await asyncio.wait_for(socket.receive_json(),timeout=5)
        except Exception:
            await socket.close(code=1008);return
        if not isinstance(auth,dict) or auth.get('type')!='authenticate' or not isinstance(auth.get('token'),str) or not hmac.compare_digest(auth['token'],runtime_token):
            await socket.send_json({'type':'error','message':'Desktop runtime authentication required.'})
            await socket.close(code=1008);return
    if not voice.prefs().cloud_allowed or not key():
        await socket.send_json({'type':'error','message':'Enable cloud audio and connect Gemini under Setup AI first.'});await socket.close(code=1008);return
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        await socket.send_json({'type':'error','message':'Install google-genai in the voice environment.'});await socket.close(code=1011);return
    model=os.getenv('VAIKUNTH_GEMINI_LIVE_MODEL','gemini-3.8-live')
    if not re.fullmatch(r'[A-Za-z0-9._-]{1,100}',model):
        await socket.close(code=1008);return
    try:
        async with genai.Client(api_key=key(),http_options={'api_version':'v1beta'}).aio as client:
            async with client.live.connect(model=model,config={'response_modalities':['AUDIO'],'system_instruction':'You are Vaikunth, a helpful personal AI. Do not claim to perform unavailable actions.'}) as session:
                await socket.send_json({'type':'ready'})
                async def upload():
                    while True:
                        frame=await socket.receive_bytes()
                        if not frame or len(frame)>32000 or len(frame)%2 or not voice.prefs().cloud_allowed: return
                        await session.send_realtime_input(audio=types.Blob(data=frame,mime_type='audio/pcm;rate=16000'))
                async def download():
                    while True:
                        async for msg in session.receive():
                            content=msg.server_content
                            if content and content.interrupted: await socket.send_json({'type':'interrupted'})
                            if content and content.model_turn:
                                for part in content.model_turn.parts or []:
                                    inline=part.inline_data
                                    if inline and inline.data and (inline.mime_type or '').startswith('audio/pcm'):
                                        await socket.send_bytes(inline.data)
                tasks=[asyncio.create_task(upload()),asyncio.create_task(download())]
                try:
                    done,_=await asyncio.wait(tasks,timeout=900,return_when=asyncio.FIRST_COMPLETED)
                    for t in done: t.result()
                finally:
                    for t in tasks:t.cancel()
                    await asyncio.gather(*tasks,return_exceptions=True)
    except WebSocketDisconnect: pass
    except Exception:
        try: await socket.send_json({'type':'error','message':'Gemini Live connection failed. Check account, model and network. No fallback.'})
        except Exception: pass
    finally:
        try: await socket.close()
        except Exception: pass

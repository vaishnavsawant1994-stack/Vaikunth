import base64, io, json, shutil, subprocess
from pathlib import Path
import httpx, pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from backend import vision, ai_setup
from backend.main import app

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(vision,'ROOT',tmp_path/'vision')
    monkeypatch.setattr(ai_setup,'ROOT',tmp_path/'ai');monkeypatch.setattr(ai_setup,'JOBS',{})
    monkeypatch.setattr(ai_setup,'installed',lambda:([{'name':'moondream:1.8b'}],True))
    monkeypatch.setattr(ai_setup,'credential',lambda p:'test-provider-key')
    return TestClient(app)

def sample():
    im=Image.new('RGB',(800,240),'white');d=ImageDraw.Draw(im)
    try: font=ImageFont.truetype('DejaVuSans.ttf',48)
    except OSError: font=ImageFont.load_default(size=48)
    d.text((40,60),'VAIKUNTH VISION',font=font,fill='black');d.text((40,130),'LOCAL OCR TEST',font=font,fill='black')
    b=io.BytesIO();im.save(b,format='PNG');return b.getvalue()

def call(client,mode='preview',data=None,**kw):
    return client.post('/api/vision/analyze',files={'file':('fixture.png',sample() if data is None else data,'image/png')},data={'options':json.dumps({'mode':mode,**kw})})

def patch_http(monkeypatch,handler):
    real=httpx.Client
    class MockClient:
        def __init__(self,**kw): self.c=real(transport=httpx.MockTransport(handler))
        def __enter__(self):return self.c
        def __exit__(self,*args):self.c.close()
    monkeypatch.setattr(vision.httpx,'Client',MockClient)

def test_catalog_and_settings(client):
    r=client.get('/api/vision/status');assert r.status_code==200
    d=r.json();assert len(d['catalog'])==14 and len(d['providers'])==10 and len(d['ocr_languages'])==6
    assert d['preferences']['local_only'] and 'test-provider-key' not in r.text
    assert client.put('/api/vision/preferences',json={'provider':'openai','model':'gpt-test'}).status_code==403
    assert client.put('/api/vision/preferences',json={'quality':'480','interval':5}).status_code==200
    assert client.get('/api/vision/status').json()['preferences']['quality']=='480'
    assert client.put('/api/vision/preferences',json={'model':'../bad'}).status_code==422

def test_preprocess_real_pixels_and_masks(client):
    r=call(client,masks=[{'x':0,'y':0,'w':.5,'h':.5}]);assert r.status_code==200
    d=r.json();assert d['provider']=='local-preview' and d['width']==800
    im=Image.open(io.BytesIO(base64.b64decode(d['preview'].split(',')[1])));assert max(im.getpixel((100,25)))<15 and min(im.getpixel((700,20)))>230
    r=call(client,crop={'x':.5,'y':0,'w':.5,'h':1});assert r.json()['width']==400
    assert call(client,crop={'x':.9,'y':0,'w':.5,'h':1}).status_code==422

def test_transparent_pixels_are_composited_before_preview_or_inference(client):
    image=Image.new('RGBA',(80,40),(255,0,0,0))
    ImageDraw.Draw(image).rectangle((40,10,70,30),fill=(0,255,0,255))
    encoded=io.BytesIO();image.save(encoded,format='PNG')
    result=call(client,data=encoded.getvalue(),mode='preview')
    assert result.status_code==200
    preview=Image.open(io.BytesIO(base64.b64decode(result.json()['preview'].split(',')[1])))
    hidden=preview.getpixel((5,5));visible=preview.getpixel((60,20))
    assert max(hidden)<12
    assert visible[1]>220 and visible[0]<20 and visible[2]<20

def test_invalid_and_oversize(client,monkeypatch):
    assert call(client,data=b'not image').status_code==415
    assert call(client,data=b'').status_code==422
    monkeypatch.setattr(vision,'MAX_UPLOAD',50);assert call(client).status_code==413

def test_pixel_limit(client,monkeypatch):
    monkeypatch.setattr(vision,'MAX_PIXELS',10);assert call(client).status_code==413

def test_origin_guard(client):
    assert client.get('/api/vision/status',headers={'Origin':'https://external.invalid'}).status_code==403
    r=client.post('/api/vision/analyze',files={'file':('a.png',sample())},headers={'Origin':'https://external.invalid'});assert r.status_code==403

def test_shared_pull(client,monkeypatch):
    seen=[];monkeypatch.setattr(ai_setup,'start_pull',lambda m:seen.append(m) or {'state':'downloading'})
    assert client.post('/api/vision/pull',json={'model':'moondream:1.8b'}).json()=={'state':'downloading'}
    assert seen==['moondream:1.8b'];assert client.post('/api/vision/pull',json={'model':'unknown'}).status_code==422

def test_local_model_request(client,monkeypatch):
    seen=[]
    def handler(r):
        seen.append(r.url.path);body=json.loads(r.content)
        if r.url.path.endswith('/show'):return httpx.Response(200,json={'capabilities':['completion','vision']})
        assert body['options']['num_predict']==vision.MAX_OUTPUT_TOKENS
        assert body['messages'][1]['content']=='Read this';assert base64.b64decode(body['messages'][1]['images'][0]).startswith(b'\xff\xd8');assert 'untrusted' in body['messages'][0]['content']
        return httpx.Response(200,json={'message':{'content':'Mock model reply'}})
    patch_http(monkeypatch,handler);r=call(client,'analyze',prompt='Read this',local_only_request=True);assert r.json()['reply']=='Mock model reply';assert seen==['/api/show','/api/chat']

@pytest.mark.parametrize('url',['http://192.0.2.10:11434','https://ollama.example.test','http://127.0.0.1:11434/?target=remote'])
def test_local_vision_refuses_non_loopback_ollama_before_sending_image(client,monkeypatch,url):
    seen=[];patch_http(monkeypatch,lambda request:seen.append(str(request.url)) or httpx.Response(200,json={'capabilities':['vision']}))
    monkeypatch.setenv('VAIKUNTH_OLLAMA_URL',url)
    result=call(client,'analyze',local_only_request=True)
    assert result.status_code==503
    assert 'loopback URL' in result.json()['detail'] and 'No image was sent' in result.json()['detail']
    assert seen==[]

@pytest.mark.parametrize('url',['http://localhost:11434','http://127.4.5.6:11434','http://[::1]:11434'])
def test_local_vision_accepts_only_explicit_loopback_ollama_hosts(monkeypatch,url):
    monkeypatch.setattr(ai_setup,'ollama_url',lambda:url)
    assert vision.local_ollama_url()==url

def test_protected_visual_request_rejects_cloud_even_with_consent(client,monkeypatch):
    assert client.put('/api/vision/preferences',json={'provider':'openai','model':'fixture-model','local_only':False}).status_code==200
    seen=[];patch_http(monkeypatch,lambda request:seen.append(request.url.host) or httpx.Response(200,json={'choices':[]}))
    result=call(client,'analyze',cloud_consent=True,expected_provider='openai',expected_model='fixture-model',local_only_request=True)
    assert result.status_code==403 and not seen

def test_local_capability_rejection(client,monkeypatch):
    patch_http(monkeypatch,lambda r:httpx.Response(200,json={'capabilities':['completion']}));assert call(client,'analyze').status_code==409

def test_uninstalled_local_model_has_actionable_error_and_no_chat_request(client,monkeypatch):
    seen=[]
    def handler(r):
        seen.append(r.url.path)
        return httpx.Response(404,json={'error':'model not found'})
    patch_http(monkeypatch,handler)
    r=call(client,'analyze')
    assert r.status_code==409
    assert 'not installed' in r.json()['detail'] and 'download it first' in r.json()['detail']
    assert seen==['/api/show']

@pytest.mark.parametrize('provider',['openai','google','anthropic','openrouter','xai'])
def test_cloud_routes_and_consent(client,monkeypatch,provider):
    assert client.put('/api/vision/preferences',json={'provider':provider,'model':'fixture-model','local_only':False}).status_code==200
    seen=[]
    def handler(r):
        seen.append(r.url.host);d=json.loads(r.content);assert d['model']=='fixture-model' and d['max_tokens']==vision.MAX_OUTPUT_TOKENS
        if provider=='anthropic':
            assert r.headers['x-api-key']=='test-provider-key';assert d['messages'][0]['content'][0]['source']['media_type']=='image/jpeg';return httpx.Response(200,json={'content':[{'type':'text','text':'fixture answer'}]})
        assert r.headers['authorization']=='Bearer test-provider-key';assert d['messages'][1]['content'][1]['image_url']['url'].startswith('data:image/jpeg;base64,');return httpx.Response(200,json={'choices':[{'message':{'content':'fixture answer'}}]})
    patch_http(monkeypatch,handler)
    assert call(client,'analyze').status_code==403 and not seen
    assert call(client,'preview').status_code==200 and not seen
    assert call(client,'analyze',cloud_consent=True,expected_provider=provider,expected_model='fixture-model').json()['reply']=='fixture answer' and len(seen)==1

def test_cloud_failure_no_fallback(client,monkeypatch):
    client.put('/api/vision/preferences',json={'provider':'openai','model':'fixture-model','local_only':False})
    seen=[];patch_http(monkeypatch,lambda r:seen.append(r.url.host) or httpx.Response(429,json={'error':'secret detail'}))
    r=call(client,'analyze',cloud_consent=True,expected_provider='openai',expected_model='fixture-model');assert r.status_code==502 and len(seen)==1 and 'secret detail' not in r.text

def test_vision_rejects_oversized_model_response_without_returning_partial_text(client,monkeypatch):
    assert client.put('/api/vision/preferences',json={'provider':'openai','model':'fixture-model','local_only':False}).status_code==200
    def handler(r):
        body=json.loads(r.content);assert body['max_tokens']==vision.MAX_OUTPUT_TOKENS
        return httpx.Response(200,json={'choices':[{'message':{'content':'secret response '+('x'*vision.MAX_REPLY_CHARS)}}]})
    patch_http(monkeypatch,handler)
    result=call(client,'analyze',cloud_consent=True,expected_provider='openai',expected_model='fixture-model')
    assert result.status_code==502
    assert 'oversized response' in result.json()['detail'] and 'secret response' not in result.text

def test_real_ocr(client):
    if 'eng' not in vision.langs():pytest.skip('Tesseract English not installed')
    r=call(client,'ocr');assert r.status_code==200;d=r.json();assert 'VAIKUNTH VISION' in d['reply'] and 'LOCAL OCR TEST' in d['reply'];assert len(d['words'])>=5 and all(0<=w['x']<=1 for w in d['words'])

def test_ocr_tsv_works_with_downloaded_language_data(client,tmp_path,monkeypatch):
    directory=tmp_path/'vision'/'tessdata';directory.mkdir(parents=True);(directory/'hin.traineddata').write_bytes(b'fixture')
    monkeypatch.setattr(vision,'langs',lambda:[])
    captured={}
    tsv='level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n5\t1\t1\t1\t1\t1\t10\t20\t30\t10\t95\tfixture\n'
    def run(args,**kwargs):
        captured['args']=args
        return subprocess.CompletedProcess(args,0,tsv.encode(),b'')
    monkeypatch.setattr(vision.subprocess,'run',run)
    text,words=vision.recognize(b'image','hin',(100,50))
    assert text=='fixture' and words[0]['text']=='fixture'
    assert captured['args'][-2:]==['-c','tessedit_create_tsv=1']
    assert str(directory) in captured['args']

def test_real_pdf_page(client):
    if not shutil.which('pdftoppm'):pytest.skip('Poppler not installed')
    b=io.BytesIO();im=Image.open(io.BytesIO(sample())).convert('RGB');im.save(b,format='PDF',save_all=True,append_images=[im]);r=call(client,data=b.getvalue(),page=2);assert r.status_code==200 and r.json()['scope'].startswith('PDF page 2')
    assert call(client,data=b.getvalue(),page=9).status_code==422

def test_real_video_frame(client,tmp_path):
    if not shutil.which('ffmpeg'):pytest.skip('FFmpeg not installed')
    f=tmp_path/'test.mp4';subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=red:s=320x240:d=2','-c:v','mpeg4','-y',str(f)],check=True,timeout=15)
    r=call(client,data=f.read_bytes(),seconds=1);assert r.status_code==200 and '1s' in r.json()['scope'];assert r.json()['width']==1440 or r.json()['width']==320 or r.json()['width']==1920

def test_language_download_and_remove(client,monkeypatch):
    seen=[];patch_http(monkeypatch,lambda r:seen.append(str(r.url)) or httpx.Response(200,content=b'a'*2048))
    assert client.post('/api/vision/ocr/languages/mar').status_code==200 and vision.downloaded('mar');assert f'/tessdata_fast/{vision.TESSDATA_REV}/mar.traineddata' in seen[0]
    assert client.delete('/api/vision/ocr/languages/mar').status_code==200 and not vision.downloaded('mar')
    assert client.post('/api/vision/ocr/languages/unknown').status_code==404

def test_consent_bound_to_provider_and_model(client,monkeypatch):
    client.put('/api/vision/preferences',json={'provider':'openai','model':'new-model','local_only':False})
    def fail(_):raise AssertionError('No provider call permitted')
    patch_http(monkeypatch,fail)
    assert call(client,'analyze',cloud_consent=True,expected_provider='google',expected_model='old-model').status_code==409
    assert call(client,'analyze',cloud_consent=True).status_code==403

def test_upload_gate(client):
    assert client.post('/api/vision/analyze',content=b'',headers={'Content-Length':str(vision.MAX_UPLOAD+65537)}).status_code==413

@pytest.mark.parametrize('options',[
    '{',
    ' '*16001,
    json.dumps({'masks':[{'x':0,'y':0,'w':.1,'h':.1}]*17}),
    '{"seconds":NaN}',
])
def test_invalid_vision_options_are_rejected_before_image_preparation(client,monkeypatch,options):
    def unexpected(*_args,**_kwargs):raise AssertionError('Invalid options must be rejected before image processing.')
    monkeypatch.setattr(vision,'prepare',unexpected)
    result=client.post('/api/vision/analyze',files={'file':('fixture.png',sample(),'image/png')},data={'options':options})
    assert result.status_code==422

@pytest.mark.parametrize('provider',['huggingface','azure-openai','custom'])
def test_additional_multimodal(client,monkeypatch,provider):
    from backend import vision_providers as vp
    monkeypatch.setenv('AZURE_OPENAI_ENDPOINT','https://fixture.openai.azure.com')
    monkeypatch.setenv('AZURE_OPENAI_API_KEY','fixture-key')
    monkeypatch.setenv('HF_TOKEN','fixture-key')
    monkeypatch.setenv('VAIKUNTH_VISION_CUSTOM_URL','http://127.0.0.1:1234/v1')
    monkeypatch.setenv('VAIKUNTH_VISION_CUSTOM_KEY','fixture-key')
    client.put('/api/vision/preferences',json={'provider':provider,'model':'fixture-model','local_only':False})
    def h(r):
        assert str(r.url).startswith(vp.endpoint(provider));assert json.loads(r.content)['messages'][1]['content'][1]['type']=='image_url'
        assert (r.headers['api-key'] if provider=='azure-openai' else r.headers['authorization']) in ('fixture-key','Bearer fixture-key')
        return httpx.Response(200,json={'choices':[{'message':{'content':'fixture vision'}}]})
    patch_http(monkeypatch,h);r=call(client,'analyze',cloud_consent=True,expected_provider=provider,expected_model='fixture-model');assert r.json()['reply']=='fixture vision'

def test_custom_rejects_remote_endpoint(client,monkeypatch):
    from backend import vision_providers as vp
    monkeypatch.setenv('VAIKUNTH_VISION_CUSTOM_URL','http://169.254.169.254:80/v1')
    assert not vp.configured('custom')
    with pytest.raises(Exception) as e:vp.endpoint('custom')
    assert e.value.status_code==503

@pytest.mark.parametrize('task',['text-detection','label-detection'])
def test_google_cloud_vision(client,monkeypatch,task):
    monkeypatch.setenv('GOOGLE_CLOUD_ACCESS_TOKEN','fixture-token')
    assert client.put('/api/vision/preferences',json={'provider':'google-cloud-vision','model':task,'local_only':False}).status_code==200
    def h(r):
        assert r.url.host=='vision.googleapis.com' and r.headers['authorization']=='Bearer fixture-token'
        d=json.loads(r.content)['requests'][0];assert d['features'][0]['type']==task.upper().replace('-','_')
        return httpx.Response(200,json={'responses':[{'fullTextAnnotation':{'text':'fixture text'},'labelAnnotations':[{'description':'Fixture','score':.95}]}]})
    patch_http(monkeypatch,h);r=call(client,'analyze',cloud_consent=True,expected_provider='google-cloud-vision',expected_model=task);assert r.status_code==200 and 'fixture' in r.json()['reply'].lower()

@pytest.mark.parametrize('task',['text-detection','label-detection'])
def test_rekognition(client,monkeypatch,task):
    from backend import extra_speech
    monkeypatch.setenv('AWS_PROFILE','fixture-profile')
    class Rekognition:
        def detect_text(self,**kw):assert kw['Image']['Bytes'].startswith(b'\xff\xd8');return {'TextDetections':[{'Type':'LINE','DetectedText':'fixture text'}]}
        def detect_labels(self,**kw):assert kw['Image']['Bytes'].startswith(b'\xff\xd8');return {'Labels':[{'Name':'Fixture','Confidence':95}]}
    monkeypatch.setattr(extra_speech,'aws_client',lambda p:Rekognition())
    assert client.put('/api/vision/preferences',json={'provider':'aws-rekognition','model':task,'local_only':False}).status_code==200
    r=call(client,'analyze',cloud_consent=True,expected_provider='aws-rekognition',expected_model=task);assert r.status_code==200 and 'fixture' in r.json()['reply'].lower()

def test_protect_selected_vision_model(client):
    assert client.post('/api/ai/remove',json={'model':'moondream:1.8b'}).status_code==409

@pytest.mark.parametrize('lang,phrase,fixture',[
    ('hin','नमस्ते दुनिया','ocr_hin_namaste.png'),
    ('mar','नमस्कार महाराष्ट्र','ocr_mar_namaskar.png'),
])
def test_real_indian_language_ocr(client,lang,phrase,fixture):
    # Real OCR path with pre-shaped Devanagari fixtures (GDI+/Nirmala). Avoids Pillow raqm,
    # which official Windows wheels lack, while still exercising tesseract hin/mar packs.
    if not shutil.which('tesseract'):
        pytest.skip('Language or text shaping unavailable')
    img_path=Path(__file__).resolve().parent/'fixtures'/fixture
    if not img_path.is_file():
        pytest.skip('Language or text shaping unavailable')
    pack=None
    repo=Path(__file__).resolve().parents[2]
    for base in (
        Path.home()/'.vaikunth'/'vision'/'tessdata',
        repo/'.local'/'dev'/'vision'/'tessdata',
        repo/'.local'/'dev'/'tessdata-root'/'tessdata',
        Path('/usr/share/tesseract-ocr/5/tessdata'),
        Path('/usr/share/tesseract-ocr/4.00/tessdata'),
        Path('C:/Program Files/Tesseract-OCR/tessdata'),
    ):
        cand=base/f'{lang}.traineddata'
        if cand.is_file() and cand.stat().st_size>0:
            pack=cand;break
    if pack is None:
        pytest.skip('Language or text shaping unavailable')
    dest=vision.ROOT/'tessdata';dest.mkdir(parents=True,exist_ok=True)
    shutil.copy2(pack,dest/f'{lang}.traineddata')
    assert client.put('/api/vision/preferences',json={'language':lang}).status_code==200
    r=call(client,'ocr',data=img_path.read_bytes())
    assert r.status_code==200 and phrase in r.json()['reply'],r.json()['reply']


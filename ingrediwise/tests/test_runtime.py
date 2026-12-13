"""Provider routing, real frontend mapping, and image-only experiment behavior."""
import json
import threading
import urllib.request
from unittest.mock import Mock

import pytest
from PIL import Image

from ingrediwise import config,llm
from ingrediwise import backup_pipeline as bp
from ingrediwise.schemas import ExtractedLabel


@pytest.mark.parametrize('provider,prefix,module,klass',[
    ('gemini','GEMINI','langchain_google_genai','ChatGoogleGenerativeAI'),
    ('anthropic','ANTHROPIC','langchain_anthropic','ChatAnthropic'),
    ('vertex','VERTEX','langchain_google_genai','ChatGoogleGenerativeAI'),
    ('ollama','OLLAMA','langchain_ollama','ChatOllama'),
    ('openai','OPENAI','langchain_openai','ChatOpenAI'),
])
def test_provider_routes_and_models(monkeypatch,provider,prefix,module,klass):
    import importlib
    monkeypatch.setattr(config,'LLM_PROVIDER',provider)
    monkeypatch.setattr(config,f'{prefix}_TEXT_MODEL','text-model')
    monkeypatch.setattr(config,f'{prefix}_VISION_MODEL','vision-model')
    monkeypatch.setenv('GOOGLE_API_KEY','test-google')
    monkeypatch.setenv('ANTHROPIC_API_KEY','test-anthropic')
    monkeypatch.setenv('OPENAI_API_KEY','test-openai')
    monkeypatch.setenv('GOOGLE_GENAI_USE_VERTEXAI','true')
    monkeypatch.setattr(config,'GOOGLE_CLOUD_PROJECT','test-project')
    monkeypatch.setattr(config,'GOOGLE_CLOUD_LOCATION','global')
    fake=Mock()
    monkeypatch.setattr(importlib.import_module(module),klass,fake)
    if provider=='vertex':
        import google.auth
        monkeypatch.setattr(google.auth,'default',lambda **kwargs:('test-credentials','test-project'))
    llm.get_text_llm()
    assert fake.call_args.kwargs['model']=='text-model'
    llm.get_vision_llm()
    assert fake.call_args.kwargs['model']=='vision-model'
    if provider=='gemini': assert fake.call_args.kwargs['vertexai'] is False
    if provider=='vertex':
        assert fake.call_args.kwargs['vertexai'] is True
        assert fake.call_args.kwargs['credentials']=='test-credentials'
        assert fake.call_args.kwargs['project']=='test-project'


@pytest.mark.parametrize('provider,key',[('anthropic','ANTHROPIC_API_KEY'),('gemini','GOOGLE_API_KEY'),('openai','OPENAI_API_KEY')])
def test_missing_keys_are_actionable(monkeypatch,provider,key):
    monkeypatch.setattr(config,'LLM_PROVIDER',provider)
    monkeypatch.delenv(key,raising=False)
    monkeypatch.delenv('GEMINI_API_KEY',raising=False)
    with pytest.raises(llm.LLMUnavailable): llm.get_text_llm()


def test_photo_only_does_not_call_database(monkeypatch):
    from ingrediwise.tools import extract,barcode
    monkeypatch.setattr(barcode,'decode_barcode',lambda _: pytest.fail('Barcode reader called in photo-only mode'))
    monkeypatch.setattr(bp,'product_from_barcode',lambda *a: pytest.fail('Database called in photo-only mode'))
    monkeypatch.setattr(extract,'extract_with_ocr',lambda _: (ExtractedLabel(ingredients=['Water','Parfum'],confidence=0.8),'Water, Parfum',[]))
    p=bp.product_from_photo(b'image',[],'cosmetic',photo_only=True)
    assert p.source=='photo-ocr' and p.ingredients_text=='Water, Parfum'


def test_real_frontend_preserves_flags_and_custom_unsupported(monkeypatch,trusted):
    from Frontend.engine_adapter import scan
    monkeypatch.setattr(config,'MODE','backup')
    r=scan(['tree_nuts','fragrance'],['custom sensitivity'],'skincare',ingredients='Water, Prunus Amygdalus Dulcis Oil, Parfum')
    assert r['demo'] is False
    assert any(m['allergy']=='tree_nuts' and m['status']=='contains' for m in r['matches'])
    assert any(m['allergy']=='fragrance' for m in r['matches'])
    assert r['unsupported']==['custom sensitivity']
    assert r['no_match']==[]
    assert any('not yet reviewed' in w for w in r['warnings'])


def test_frontend_photo_input_reaches_real_pipeline(monkeypatch,trusted):
    from Frontend import engine_adapter as adapter
    import base64
    monkeypatch.setattr(config,'MODE','backup')
    observed={}
    # Use a real analysis result while observing the input dispatch.
    expected=bp.run(adapter._profile(['fragrance']),text='Water, Parfum',category='cosmetic')
    monkeypatch.setattr(bp,'run',lambda profile,**kw: (observed.update(kw),expected)[1])
    data='data:image/png;base64,'+base64.b64encode(b'original image bytes').decode()
    r=adapter.scan(['fragrance'],[],'skincare',photo=data)
    assert observed['image']==b'original image bytes' and observed['photo_only'] is True
    assert r['engine']['mode']=='backup'


def test_frontend_http_uses_backend(monkeypatch,trusted):
    from Frontend.server import Handler
    from http.server import ThreadingHTTPServer
    monkeypatch.delenv('IW_FRONTEND_DEMO',raising=False)
    monkeypatch.setattr(config,'MODE','backup')
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
        assert urllib.request.urlopen(base+'/').status==200
        settings=json.load(urllib.request.urlopen(base+'/api/config'))
        assert settings['cloud'] is False and settings['demo'] is False
        payload={'allergies':['tree_nuts'],'category':'food','ingredients':'Sugar, Almond, Salt'}
        request=urllib.request.Request(base+'/api/scan',json.dumps(payload).encode(),{'Content-Type':'application/json'})
        response=json.load(urllib.request.urlopen(request))
        assert response['demo'] is False and response['engine']['source']=='text'
        assert any(m['allergy']=='tree_nuts' for m in response['matches'])
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_zxing_windows_barcode_path():
    import io
    import zxingcpp
    from ingrediwise.tools.barcode import decode_barcode
    code=zxingcpp.create_barcode('4901301253545',zxingcpp.BarcodeFormat.EAN13)
    img=Image.fromarray(zxingcpp.write_barcode_to_image(code,scale=4))
    out=io.BytesIO()
    img.save(out,format='PNG')
    assert decode_barcode(out.getvalue())=='4901301253545'


def test_cloud_photo_readers_disclose_label_only_scope(monkeypatch):
    from Frontend import server
    monkeypatch.setattr(config,'MODE','backup')
    monkeypatch.setattr(config,'PHOTO_READERS',['openai','tesseract'])
    handler=Mock()
    handler.path='/api/config'
    server.Handler.do_GET(handler)
    settings=handler._send_json.call_args.args[1]
    assert settings['cloud'] is True
    assert settings['cloud_scope']=='label_only'


def test_photo_only_never_substitutes_database_when_reader_fails(monkeypatch):
    monkeypatch.setattr(bp,'read_photo',Mock(side_effect=bp.InputError('unreadable')))
    monkeypatch.setattr(bp,'product_from_barcode',lambda *args:pytest.fail('Database lookup in photo-only mode'))
    with pytest.raises(bp.InputError,match='unreadable'):
        bp.product_from_photo(b'image',[],photo_only=True)

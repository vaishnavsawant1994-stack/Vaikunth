import httpx
import pytest
from fastapi import HTTPException

from backend import ai_setup


class ModelListResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status

    def raise_for_status(self):
        if self.status >= 400:
            request = httpx.Request('GET', 'https://provider.invalid/models')
            response = httpx.Response(self.status, request=request)
            raise httpx.HTTPStatusError('fixture provider error', request=request, response=response)

    def json(self):
        return self.payload


def test_gemini_discovery_paginates_and_returns_only_chat_capable_ids(monkeypatch):
    calls = []
    pages = [
        {'models': [
            {'name': 'models/gemini-flash', 'supportedGenerationMethods': ['generateContent']},
            {'name': 'models/gemini-flash-latest', 'supportedGenerationMethods': ['generateContent']},
            {'name': 'models/gemini-flash-image', 'supportedGenerationMethods': ['generateContent']},
            {'name': 'models/gemini-flash-preview-tts', 'supportedGenerationMethods': ['generateContent']},
            {'name': 'models/gemini-4-live', 'supportedGenerationMethods': ['generateContent']},
            {'name': 'models/gemini-computer-use-preview', 'supportedGenerationMethods': ['generateContent']},
            {'name': 'models/gemini-nano-banana-3', 'supportedGenerationMethods': ['generateContent']},
            {'name': 'models/lyria-3.5', 'supportedGenerationMethods': ['generateContent']},
            {'name': 'models/gemma-4-31b-it', 'supportedGenerationMethods': ['generateContent']},
            {'name': 'models/gemini-audio', 'supportedGenerationMethods': ['generateAudio']},
            {'name': 'models/gemini-embed', 'supportedGenerationMethods': ['embedContent']},
            {'name': 'models/gemini-no-methods'},
        ], 'nextPageToken': 'page-2'},
        {'models': [
            {'name': 'models/gemini-pro', 'supportedGenerationMethods': ['countTokens', 'generateContent']},
            {'name': 'models/gemini-flash', 'supportedGenerationMethods': ['generateContent']},
        ]},
    ]

    class Client:
        def __init__(self, **kwargs):
            assert kwargs == {'timeout': 15, 'trust_env': False}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, *, headers, params):
            calls.append((url, headers, params))
            return ModelListResponse(pages[len(calls) - 1])

    monkeypatch.setattr(ai_setup.httpx, 'Client', Client)
    assert ai_setup.models('google', 'fixture-secret') == ['gemini-flash', 'gemini-flash-latest', 'gemini-pro', 'gemma-4-31b-it']
    assert len(calls) == 2
    assert calls[0][0] == 'https://generativelanguage.googleapis.com/v1beta/models'
    assert calls[0][1] == {'x-goog-api-key': 'fixture-secret'}
    assert calls[0][2] == {'pageSize': 100}
    assert calls[1][2] == {'pageSize': 100, 'pageToken': 'page-2'}


def test_gemini_discovery_stops_repeated_page_token(monkeypatch):
    calls = []

    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def get(self, url, **kwargs):
            calls.append(kwargs['params'])
            return ModelListResponse({'models': [], 'nextPageToken': 'same'})

    monkeypatch.setattr(ai_setup.httpx, 'Client', Client)
    assert ai_setup.models('google', 'fixture-secret') == []
    assert len(calls) == 2


def test_gemini_discovery_hides_provider_error_and_credential(monkeypatch):
    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def get(self, *args, **kwargs): return ModelListResponse({}, status=401)

    monkeypatch.setattr(ai_setup.httpx, 'Client', Client)
    with pytest.raises(HTTPException) as error:
        ai_setup.models('google', 'fixture-secret')
    assert error.value.status_code == 502
    assert 'fixture-secret' not in str(error.value.detail)


def test_other_provider_model_discovery_keeps_openai_compatible_path(monkeypatch):
    seen = []

    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def get(self, url, *, headers):
            seen.append((url, headers))
            return ModelListResponse({'data': [{'id': 'model-b'}, {'id': 'model-a'}, {'name': 'ignored'}]})

    monkeypatch.setattr(ai_setup.httpx, 'Client', Client)
    assert ai_setup.models('openrouter', 'fixture-secret') == ['model-a', 'model-b']
    assert seen == [(ai_setup.PROVIDERS['openrouter'][1] + '/models', {'Authorization': 'Bearer fixture-secret'})]

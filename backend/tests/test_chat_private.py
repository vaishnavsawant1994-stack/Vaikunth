import json
import os

import pytest

from backend import chat_private as private


def test_passphrase_envelope_wraps_random_folder_key_and_authenticates_folder():
    folder = 'synthetic-private-folder'
    key, envelope = private.create_key_envelope(folder, passphrase='synthetic long passphrase')
    assert len(key) == private.KEY_BYTES
    assert envelope['version'] == 1
    assert set(envelope['wrappers']) == {'passphrase'}
    encoded = private.envelope_json(envelope)
    assert key.hex() not in encoded
    assert private.unlock_folder_key(folder, json.loads(encoded), method='passphrase', passphrase='synthetic long passphrase') == key
    with pytest.raises(ValueError, match='incorrect'):
        private.unlock_folder_key(folder, envelope, method='passphrase', passphrase='wrong passphrase')
    with pytest.raises(ValueError, match='incorrect'):
        private.unlock_folder_key('different-folder', envelope, method='passphrase', passphrase='synthetic long passphrase')


def test_dual_envelope_allows_either_protection_method(monkeypatch):
    monkeypatch.setattr(private, '_dpapi_protect', lambda key, entropy: b'test-dpapi:' + key + entropy)
    monkeypatch.setattr(private, '_dpapi_unprotect', lambda blob, entropy: blob[len(b'test-dpapi:'): -len(entropy)])
    folder = 'synthetic-dual-folder'
    key, envelope = private.create_key_envelope(folder, passphrase='second recovery path', dpapi=True)
    assert set(envelope['wrappers']) == {'dpapi', 'passphrase'}
    assert private.unlock_folder_key(folder, envelope, method='dpapi') == key
    assert private.unlock_folder_key(folder, envelope, method='passphrase', passphrase='second recovery path') == key


def test_sealed_values_bind_ciphertext_to_folder_and_record_and_detect_tampering():
    key = b'K' * private.KEY_BYTES
    folder = 'synthetic-folder'
    record = 'synthetic-message-1'
    sealed = private.seal(folder, record, 'synthetic private message'.encode(), key)
    assert sealed.startswith('v1.')
    assert private.unseal(folder, record, sealed, key) == b'synthetic private message'
    for other_folder, other_record in ((folder, 'different-message'), ('different-folder', record)):
        with pytest.raises(ValueError, match='authentication'):
            private.unseal(other_folder, other_record, sealed, key)
    raw = bytearray(private._unb64(sealed[3:], max_bytes=16 * 1024 * 1024))
    raw[-1] ^= 1
    tampered = 'v1.' + private._b64(bytes(raw))
    with pytest.raises(ValueError, match='authentication'):
        private.unseal(folder, record, tampered, key)


def test_private_folder_envelope_requires_a_protection_method():
    with pytest.raises(ValueError, match='Choose Windows'):
        private.create_key_envelope('synthetic-folder')
    with pytest.raises(ValueError, match='Windows account key protection failed'):
        private.unlock_folder_key('synthetic-folder', {'version': 1, 'wrappers': {'dpapi': 'AA=='}}, method='dpapi')


@pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI acceptance requires Windows.')
def test_windows_dpapi_wraps_folder_key_for_current_account():
    folder = 'synthetic-dpapi-folder'
    key, envelope = private.create_key_envelope(folder, dpapi=True)
    assert private.unlock_folder_key(folder, envelope, method='dpapi') == key
    with pytest.raises(ValueError, match='account key protection failed'):
        private.unlock_folder_key('other-synthetic-folder', envelope, method='dpapi')

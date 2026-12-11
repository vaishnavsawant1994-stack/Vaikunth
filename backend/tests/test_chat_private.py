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


def test_private_value_limit_is_symmetric_for_seal_and_unseal():
    key = b'K' * private.KEY_BYTES
    maximum = private.MAX_PRIVATE_VALUE_BYTES - private.NONCE_BYTES - 16
    payload = b'x' * maximum
    sealed = private.seal('synthetic-folder', 'synthetic-message', payload, key)
    assert private.unseal('synthetic-folder', 'synthetic-message', sealed, key) == payload
    with pytest.raises(ValueError, match='16 MiB limit'):
        private.seal('synthetic-folder', 'synthetic-message', payload + b'x', key)


def test_managed_private_attachment_bytes_are_folder_and_id_bound():
    key = b'A' * private.KEY_BYTES
    folder = 'synthetic-private-folder'
    attachment_id = 'synthetic-attachment-id'
    payload = b'private synthetic attachment payload'
    sealed = private.seal_attachment(folder, attachment_id, payload, key)
    assert sealed.startswith(private.PRIVATE_ATTACHMENT_MAGIC)
    assert payload not in sealed
    assert private.unseal_attachment(folder, attachment_id, sealed, key) == payload
    for other_folder, other_attachment, other_key in (
        ('different-private-folder', attachment_id, key),
        (folder, 'different-attachment-id', key),
        (folder, attachment_id, b'B' * private.KEY_BYTES),
    ):
        with pytest.raises(ValueError, match='authentication'):
            private.unseal_attachment(other_folder, other_attachment, sealed, other_key)
    tampered = bytearray(sealed)
    tampered[-1] ^= 1
    with pytest.raises(ValueError, match='authentication'):
        private.unseal_attachment(folder, attachment_id, bytes(tampered), key)


def test_private_attachment_binary_envelope_has_symmetric_size_bounds():
    key = b'A' * private.KEY_BYTES
    maximum = private.MAX_PRIVATE_ATTACHMENT_BYTES
    payload = b'x' * maximum
    sealed = private.seal_attachment('synthetic-private-folder', 'synthetic-attachment', payload, key)
    assert len(sealed) == len(private.PRIVATE_ATTACHMENT_MAGIC) + private.NONCE_BYTES + len(payload) + 16
    assert private.unseal_attachment('synthetic-private-folder', 'synthetic-attachment', sealed, key) == payload
    with pytest.raises(ValueError, match='25 MB limit'):
        private.seal_attachment('synthetic-private-folder', 'synthetic-attachment', payload + b'x', key)
    with pytest.raises(ValueError, match='envelope size'):
        private.unseal_attachment('synthetic-private-folder', 'synthetic-attachment', sealed + b'x', key)


def test_private_values_reject_malformed_key_types():
    with pytest.raises(ValueError, match='Invalid private-folder plaintext or key'):
        private.seal('synthetic-folder', 'synthetic-message', b'x', 'not-a-key')
    with pytest.raises(ValueError, match='Invalid encrypted private-folder value'):
        private.unseal('synthetic-folder', 'synthetic-message', 'v1.AA==', 'not-a-key')


def test_private_folder_envelope_requires_a_protection_method():
    with pytest.raises(ValueError, match='Choose Windows'):
        private.create_key_envelope('synthetic-folder')
    with pytest.raises(ValueError, match='Windows account key protection failed'):
        private.unlock_folder_key('synthetic-folder', {'version': 1, 'wrappers': {'dpapi': 'AA=='}}, method='dpapi')


def test_recovery_draft_storage_is_explicitly_marked_and_legacy_rows_remain_readable(monkeypatch):
    monkeypatch.setattr(private.os, 'name', 'posix')
    content = 'draft with Unicode: नमस्ते'
    stored = private.protect_recovery_draft('synthetic-draft', content)
    assert stored.startswith('plain1.') and content not in stored
    assert private.unprotect_recovery_draft('synthetic-draft', stored) == content
    assert private.unprotect_recovery_draft('synthetic-draft', 'legacy plain draft') == 'legacy plain draft'


@pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI acceptance requires Windows.')
def test_windows_dpapi_protects_recovery_draft_and_binds_it_to_draft_id():
    content = 'synthetic Windows recovery draft'
    stored = private.protect_recovery_draft('synthetic-draft-1', content)
    assert stored.startswith('dpapi1.') and content not in stored
    assert private.unprotect_recovery_draft('synthetic-draft-1', stored) == content
    with pytest.raises(ValueError, match='Windows account key protection failed'):
        private.unprotect_recovery_draft('synthetic-draft-2', stored)


def test_inference_recovery_input_is_explicitly_marked_and_legacy_rows_remain_readable(monkeypatch):
    monkeypatch.setattr(private.os, 'name', 'posix')
    request_id='synthetic-inference-request'
    content='sensitive synthetic request input'
    stored=private.protect_inference_recovery_input(request_id,content)
    assert stored.startswith('plainq1.') and content not in stored
    assert private.unprotect_inference_recovery_input(request_id,stored)==content
    assert private.unprotect_inference_recovery_input(request_id,'legacy plaintext input')=='legacy plaintext input'


def test_inference_recovery_result_is_explicitly_marked_and_legacy_rows_remain_readable(monkeypatch):
    monkeypatch.setattr(private.os, 'name', 'posix')
    request_id='synthetic-inference-result'
    content='{"reply":"synthetic response"}'
    stored=private.protect_inference_recovery_result(request_id,content)
    assert stored.startswith('plainr1.') and content not in stored
    assert private.unprotect_inference_recovery_result(request_id,stored)==content
    assert private.unprotect_inference_recovery_result(request_id,'{"legacy":true}')=='{"legacy":true}'


@pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI acceptance requires Windows.')
def test_windows_dpapi_protects_inference_recovery_result_and_binds_it_to_request_id():
    request_id='synthetic-inference-result-1'
    content='{"reply":"synthetic Windows response"}'
    stored=private.protect_inference_recovery_result(request_id,content)
    assert stored.startswith('dpapir1.') and content not in stored
    assert private.unprotect_inference_recovery_result(request_id,stored)==content
    with pytest.raises(ValueError, match='Windows account key protection failed'):
        private.unprotect_inference_recovery_result('synthetic-inference-result-2',stored)


@pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI acceptance requires Windows.')
def test_windows_dpapi_protects_inference_recovery_input_and_binds_it_to_request_id():
    request_id='synthetic-inference-request-1'
    content='synthetic Windows inference recovery input'
    stored=private.protect_inference_recovery_input(request_id,content)
    assert stored.startswith('dpapiq1.') and content not in stored
    assert private.unprotect_inference_recovery_input(request_id,stored)==content
    with pytest.raises(ValueError, match='Windows account key protection failed'):
        private.unprotect_inference_recovery_input('synthetic-inference-request-2',stored)


@pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI acceptance requires Windows.')
def test_windows_dpapi_wraps_folder_key_for_current_account():
    folder = 'synthetic-dpapi-folder'
    key, envelope = private.create_key_envelope(folder, dpapi=True)
    assert private.unlock_folder_key(folder, envelope, method='dpapi') == key
    with pytest.raises(ValueError, match='account key protection failed'):
        private.unlock_folder_key('other-synthetic-folder', envelope, method='dpapi')


@pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI acceptance requires Windows.')
def test_windows_dual_wrapper_supports_account_and_passphrase_recovery():
    folder = 'synthetic-dual-windows-folder'
    passphrase = 'synthetic portable recovery phrase 2026'
    key, envelope = private.create_key_envelope(folder, passphrase=passphrase, dpapi=True)
    assert set(envelope['wrappers']) == {'dpapi', 'passphrase'}
    assert private.unlock_folder_key(folder, envelope, method='dpapi') == key
    assert private.unlock_folder_key(folder, envelope, method='passphrase', passphrase=passphrase) == key
    with pytest.raises(ValueError, match='incorrect'):
        private.unlock_folder_key(folder, envelope, method='passphrase', passphrase='wrong phrase')
    with pytest.raises(ValueError, match='account key protection failed'):
        private.unlock_folder_key('another-synthetic-folder', envelope, method='dpapi')


def test_unlocked_key_cache_expires_caps_and_locks_keys():
    private.lock_all_folders()
    old_cap = private.MAX_UNLOCKED_FOLDERS
    try:
        first = b'A' * private.KEY_BYTES
        second = b'B' * private.KEY_BYTES
        private.cache_unlocked_key('synthetic-cache-a', first, now=1.0)
        assert private.cached_unlocked_key('synthetic-cache-a', now=2.0) == first
        assert private.cached_unlocked_key('synthetic-cache-a', now=2.0 + private.KEY_CACHE_TTL_SECONDS + 1) is None
        private.cache_unlocked_key('synthetic-cache-a', first, now=10.0)
        private.lock_folder('synthetic-cache-a')
        assert private.cached_unlocked_key('synthetic-cache-a', now=11.0) is None
        private.MAX_UNLOCKED_FOLDERS = 2
        private.cache_unlocked_key('synthetic-cache-a', first, now=20.0)
        private.cache_unlocked_key('synthetic-cache-b', second, now=21.0)
        assert private.cached_unlocked_key('synthetic-cache-a', now=21.5) == first
        private.cache_unlocked_key('synthetic-cache-c', b'C' * private.KEY_BYTES, now=22.0)
        assert private.cached_unlocked_key('synthetic-cache-a', now=23.0) == first
        assert private.cached_unlocked_key('synthetic-cache-b', now=23.0) is None
        private.cache_unlocked_key('synthetic-cache-d', b'D' * private.KEY_BYTES, now=24.0)
        assert private.cached_unlocked_key('synthetic-cache-a', now=25.0) == first
        assert private.cached_unlocked_key('synthetic-cache-c', now=25.0) is None
        assert private.cached_unlocked_key('synthetic-cache-d', now=25.0) == b'D' * private.KEY_BYTES
    finally:
        private.MAX_UNLOCKED_FOLDERS = old_cap
        private.lock_all_folders()

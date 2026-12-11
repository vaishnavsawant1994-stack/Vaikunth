import base64

import pytest

from backend import attachment_crypto, voice


class MemoryKeyring:
    def __init__(self):
        self.values = {}

    def get_password(self, service, name):
        return self.values.get((service, name))

    def set_password(self, service, name, value):
        self.values[(service, name)] = value


def test_attachment_ciphertext_roundtrip_and_identifier_binding(monkeypatch):
    store = MemoryKeyring()
    monkeypatch.setattr(voice, 'keyring', lambda: store)
    payload = b'synthetic attachment plaintext only'
    encrypted = attachment_crypto.encrypt('synthetic-attachment-1', payload)
    assert encrypted.startswith(attachment_crypto.MAGIC)
    assert payload not in encrypted
    assert attachment_crypto.decrypt('synthetic-attachment-1', encrypted) == payload
    with pytest.raises(ValueError, match='authentication'):
        attachment_crypto.decrypt('synthetic-attachment-2', encrypted)


def test_attachment_ciphertext_rejects_tampering_and_malformed_key(monkeypatch):
    store = MemoryKeyring()
    monkeypatch.setattr(voice, 'keyring', lambda: store)
    encrypted = bytearray(attachment_crypto.encrypt('synthetic-attachment', b'payload'))
    encrypted[-1] ^= 1
    with pytest.raises(ValueError, match='authentication'):
        attachment_crypto.decrypt('synthetic-attachment', bytes(encrypted))
    store.values[(attachment_crypto.KEY_SERVICE, attachment_crypto.KEY_NAME)] = base64.urlsafe_b64encode(b'short').decode()
    with pytest.raises(ValueError, match='credential store is invalid'):
        attachment_crypto.decrypt('synthetic-attachment', bytes(encrypted))


def test_attachment_decrypt_preserves_legacy_plaintext_until_migration():
    assert attachment_crypto.decrypt('legacy-attachment-id', b'legacy bytes') == b'legacy bytes'


def test_attachment_cipher_rejects_oversized_values():
    with pytest.raises(ValueError, match='size limit'):
        attachment_crypto.encrypt('synthetic-attachment', b'x' * (attachment_crypto.MAX_FILE_BYTES + 1))

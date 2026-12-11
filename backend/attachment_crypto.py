"""Authenticated encryption for managed attachment files at rest.

The AES key is stored only in the operating-system credential store. Files
created before this format remain readable and are explicitly identified by
their database encryption flag until a verified legacy migration is run.
"""
from __future__ import annotations

import base64
import os
import threading

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b'VAF1'
NONCE_BYTES = 12
KEY_BYTES = 32
MAX_FILE_BYTES = 25 * 1024 * 1024
KEY_SERVICE = 'Vaikunth Attachment Storage'
KEY_NAME = 'managed-attachments-v1'
_KEY_LOCK = threading.Lock()


def _key() -> bytes:
    from backend import voice

    with _KEY_LOCK:
        store = voice.keyring()
        encoded = store.get_password(KEY_SERVICE, KEY_NAME)
        if encoded is None:
            key = os.urandom(KEY_BYTES)
            store.set_password(KEY_SERVICE, KEY_NAME, base64.urlsafe_b64encode(key).decode('ascii'))
            # Read back so a failed or non-persistent credential backend is rejected.
            encoded = store.get_password(KEY_SERVICE, KEY_NAME)
        try:
            key = base64.b64decode(encoded, altchars=b'-_', validate=True)
        except (ValueError, TypeError) as exc:
            raise ValueError('The managed attachment key in the OS credential store is invalid.') from exc
        if len(key) != KEY_BYTES:
            raise ValueError('The managed attachment key in the OS credential store is invalid.')
        return key


def encrypt(attachment_id: str, plaintext: bytes) -> bytes:
    if not isinstance(attachment_id, str) or not attachment_id or len(attachment_id) > 64:
        raise ValueError('Invalid attachment ID.')
    if not isinstance(plaintext, bytes) or len(plaintext) > MAX_FILE_BYTES:
        raise ValueError('Attachment exceeds the encrypted storage size limit.')
    nonce = os.urandom(NONCE_BYTES)
    aad = b'Vaikunth managed attachment v1:' + attachment_id.encode('utf-8')
    return MAGIC + nonce + AESGCM(_key()).encrypt(nonce, plaintext, aad)


def decrypt(attachment_id: str, ciphertext: bytes) -> bytes:
    if not isinstance(attachment_id, str) or not attachment_id or len(attachment_id) > 64:
        raise ValueError('Invalid attachment ID.')
    if not isinstance(ciphertext, bytes):
        raise ValueError('Invalid encrypted attachment.')
    if not ciphertext.startswith(MAGIC):
        return ciphertext  # Legacy plaintext; migration status is stored in SQLite.
    if len(ciphertext) < len(MAGIC) + NONCE_BYTES + 16 or len(ciphertext) > MAX_FILE_BYTES + len(MAGIC) + NONCE_BYTES + 16:
        raise ValueError('Invalid encrypted attachment.')
    nonce = ciphertext[len(MAGIC):len(MAGIC) + NONCE_BYTES]
    aad = b'Vaikunth managed attachment v1:' + attachment_id.encode('utf-8')
    try:
        plaintext = AESGCM(_key()).decrypt(nonce, ciphertext[len(MAGIC) + NONCE_BYTES:], aad)
    except InvalidTag as exc:
        raise ValueError('Encrypted attachment failed authentication.') from exc
    if len(plaintext) > MAX_FILE_BYTES:
        raise ValueError('Decrypted attachment exceeds the supported size limit.')
    return plaintext

"""Cryptographic primitives for per-folder private Chat data.

This module only wraps and encrypts folder keys and payload bytes. Callers must
still enforce authorization, keep unlocked keys in memory only, and ensure all
private fields are excluded from indexes and backups unless explicitly sealed.
"""
from __future__ import annotations

import base64
import ctypes
import json
import os
import threading
import time
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ENVELOPE_VERSION = 1
KDF_N = 2**15
KDF_R = 8
KDF_P = 1
KEY_BYTES = 32
NONCE_BYTES = 12
SALT_BYTES = 16
MAX_PASSPHRASE_BYTES = 1024
MAX_PRIVATE_VALUE_BYTES = 16 * 1024 * 1024
# Managed attachment uploads currently cap payloads at 25 MB. Keep this binary
# envelope separate from the smaller base64-backed private JSON value format.
MAX_PRIVATE_ATTACHMENT_BYTES = 25_000_000
PRIVATE_ATTACHMENT_MAGIC = b'VPA1'
KEY_CACHE_TTL_SECONDS = 15 * 60
MAX_UNLOCKED_FOLDERS = 64
_CACHE_LOCK = threading.RLock()
_UNLOCKED_KEYS: dict[str, tuple[bytes, float]] = {}


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode('ascii')


def _unb64(value: Any, *, max_bytes: int) -> bytes:
    if not isinstance(value, str) or len(value) > max_bytes * 2:
        raise ValueError('Invalid private-folder key envelope.')
    try:
        result = base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError('Invalid private-folder key envelope.') from exc
    if len(result) > max_bytes:
        raise ValueError('Invalid private-folder key envelope.')
    return result


def _folder_entropy(folder_id: str) -> bytes:
    if not isinstance(folder_id, str) or not folder_id or len(folder_id) > 64:
        raise ValueError('Invalid private folder ID.')
    return b'Vaikunth private folder key v1:' + folder_id.encode('utf-8')


def _draft_entropy(draft_id: str) -> bytes:
    if not isinstance(draft_id, str) or not draft_id or len(draft_id) > 64:
        raise ValueError('Invalid recovery draft ID.')
    return b'Vaikunth recovery draft v1:' + draft_id.encode('utf-8')


def _request_entropy(request_id: str) -> bytes:
    if not isinstance(request_id, str) or not request_id or len(request_id) > 64:
        raise ValueError('Invalid inference recovery request ID.')
    return b'Vaikunth inference recovery input v1:' + request_id.encode('utf-8')


def _response_entropy(request_id: str) -> bytes:
    if not isinstance(request_id, str) or not request_id or len(request_id) > 64:
        raise ValueError('Invalid inference recovery request ID.')
    return b'Vaikunth inference recovery response v1:' + request_id.encode('utf-8')


def protect_recovery_draft(draft_id: str, content: str) -> str:
    """Protect a durable draft with Windows account DPAPI where available.

    Other platforms use an explicit plaintext marker; this is compatibility,
    not encryption. Older unmarked rows remain readable by the inverse helper.
    """
    entropy = _draft_entropy(draft_id)
    if not isinstance(content, str) or len(content) > 12_000:
        raise ValueError('Recovery draft exceeds the composer limit.')
    raw = content.encode('utf-8')
    if os.name == 'nt':
        return 'dpapi1.' + _b64(_dpapi_protect(raw, entropy))
    return 'plain1.' + _b64(raw)


def unprotect_recovery_draft(draft_id: str, stored: str) -> str:
    """Read DPAPI-protected, explicitly plaintext, or legacy draft rows."""
    entropy = _draft_entropy(draft_id)
    if not isinstance(stored, str):
        raise ValueError('Invalid recovery draft value.')
    if stored.startswith('dpapi1.'):
        raw = _unb64(stored[7:], max_bytes=64_000)
        decoded = _dpapi_unprotect(raw, entropy)
    elif stored.startswith('plain1.'):
        decoded = _unb64(stored[7:], max_bytes=48_000)
    else:
        # v0 draft rows were stored as plain UTF-8 text.
        decoded = stored.encode('utf-8')
    result = decoded.decode('utf-8')
    if len(result) > 12_000:
        raise ValueError('Recovery draft exceeds the composer limit.')
    return result


def protect_inference_recovery_input(request_id: str, content: str) -> str:
    """Protect retained, opt-in inference input with a request-bound Windows key.

    Legacy request rows remain readable by ``unprotect_inference_recovery_input``.
    Other platforms store an explicit plaintext marker, not encrypted content.
    """
    entropy = _request_entropy(request_id)
    if not isinstance(content, str) or len(content) > 12_000:
        raise ValueError('Inference recovery input exceeds the message limit.')
    raw = content.encode('utf-8')
    if os.name == 'nt':
        return 'dpapiq1.' + _b64(_dpapi_protect(raw, entropy))
    return 'plainq1.' + _b64(raw)


def unprotect_inference_recovery_input(request_id: str, stored: str) -> str:
    """Read current DPAPI/plain-marker values and older plaintext request rows."""
    entropy = _request_entropy(request_id)
    if not isinstance(stored, str):
        raise ValueError('Invalid inference recovery input.')
    if stored.startswith('dpapiq1.'):
        decoded = _dpapi_unprotect(_unb64(stored[8:], max_bytes=64_000), entropy)
    elif stored.startswith('plainq1.'):
        decoded = _unb64(stored[8:], max_bytes=48_000)
    else:
        # Previous versions wrote the retained request input directly as UTF-8.
        decoded = stored.encode('utf-8')
    result = decoded.decode('utf-8')
    if len(result) > 12_000:
        raise ValueError('Inference recovery input exceeds the message limit.')
    return result


def protect_inference_recovery_result(request_id: str, content: str) -> str:
    """Protect opt-in completed response JSON with request-bound Windows DPAPI."""
    entropy = _response_entropy(request_id)
    if not isinstance(content, str) or len(content.encode('utf-8')) > MAX_PRIVATE_VALUE_BYTES:
        raise ValueError('Inference recovery result exceeds the size limit.')
    raw = content.encode('utf-8')
    if os.name == 'nt':
        return 'dpapir1.' + _b64(_dpapi_protect(raw, entropy))
    return 'plainr1.' + _b64(raw)


def unprotect_inference_recovery_result(request_id: str, stored: str) -> str:
    """Read protected results and legacy JSON values without rewriting old rows."""
    entropy = _response_entropy(request_id)
    if not isinstance(stored, str):
        raise ValueError('Invalid inference recovery result.')
    if stored.startswith('dpapir1.'):
        # DPAPI adds a small header around the bounded plaintext payload.
        decoded = _dpapi_unprotect(_unb64(stored[8:], max_bytes=MAX_PRIVATE_VALUE_BYTES + 4096), entropy)
    elif stored.startswith('plainr1.'):
        decoded = _unb64(stored[8:], max_bytes=MAX_PRIVATE_VALUE_BYTES)
    else:
        # Earlier versions stored response metadata and opt-in reply JSON directly.
        decoded = stored.encode('utf-8')
    result = decoded.decode('utf-8')
    if len(result.encode('utf-8')) > MAX_PRIVATE_VALUE_BYTES:
        raise ValueError('Inference recovery result exceeds the size limit.')
    return result


def _passphrase_key(passphrase: str, salt: bytes) -> bytes:
    if not isinstance(passphrase, str) or not passphrase.strip() or len(passphrase.encode('utf-8')) > MAX_PASSPHRASE_BYTES:
        raise ValueError('Enter a non-empty folder passphrase of at most 1024 UTF-8 bytes.')
    return __import__('hashlib').scrypt(
        passphrase.encode('utf-8'), salt=salt, n=KDF_N, r=KDF_R, p=KDF_P,
        dklen=KEY_BYTES, maxmem=128 * 1024 * 1024,
    )


class _DataBlob(ctypes.Structure):
    _fields_ = [('cbData', ctypes.c_uint32), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(data: bytes, entropy: bytes, *, protect: bool) -> bytes:
    if os.name != 'nt':
        raise RuntimeError('Windows DPAPI is available only in the native Windows runtime.')
    crypt32 = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    input_buffer = ctypes.create_string_buffer(data)
    entropy_buffer = ctypes.create_string_buffer(entropy)
    input_blob = _DataBlob(len(data), ctypes.cast(input_buffer, ctypes.POINTER(ctypes.c_ubyte)))
    entropy_blob = _DataBlob(len(entropy), ctypes.cast(entropy_buffer, ctypes.POINTER(ctypes.c_ubyte)))
    output_blob = _DataBlob()
    if protect:
        fn = crypt32.CryptProtectData
        fn.argtypes = [ctypes.POINTER(_DataBlob), ctypes.c_wchar_p, ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_DataBlob)]
        fn.restype = ctypes.c_int
        ok = fn(ctypes.byref(input_blob), 'Vaikunth private folder key', ctypes.byref(entropy_blob), None, None, 0x1, ctypes.byref(output_blob))
    else:
        fn = crypt32.CryptUnprotectData
        fn.argtypes = [ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_DataBlob)]
        fn.restype = ctypes.c_int
        ok = fn(ctypes.byref(input_blob), None, ctypes.byref(entropy_blob), None, None, 0x1, ctypes.byref(output_blob))
    if not ok:
        raise ValueError('Windows account key protection failed.')
    try:
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p
        kernel32.LocalFree(output_blob.pbData)


def _dpapi_protect(key: bytes, entropy: bytes) -> bytes:
    return _dpapi(key, entropy, protect=True)


def _dpapi_unprotect(blob: bytes, entropy: bytes) -> bytes:
    return _dpapi(blob, entropy, protect=False)


def create_key_envelope(folder_id: str, *, passphrase: str | None = None, dpapi: bool = False) -> tuple[bytes, dict[str, Any]]:
    """Create one random folder key and protect it by either or both methods."""
    entropy = _folder_entropy(folder_id)
    if passphrase is None and not dpapi:
        raise ValueError('Choose Windows account protection, a folder passphrase, or both.')
    key = os.urandom(KEY_BYTES)
    wrappers: dict[str, Any] = {}
    if dpapi:
        wrappers['dpapi'] = _b64(_dpapi_protect(key, entropy))
    if passphrase is not None:
        salt = os.urandom(SALT_BYTES)
        nonce = os.urandom(NONCE_BYTES)
        wrapping_key = _passphrase_key(passphrase, salt)
        wrappers['passphrase'] = {
            'salt': _b64(salt), 'nonce': _b64(nonce),
            'wrapped_key': _b64(AESGCM(wrapping_key).encrypt(nonce, key, entropy)),
            'kdf': {'name': 'scrypt', 'n': KDF_N, 'r': KDF_R, 'p': KDF_P},
        }
    return key, {'version': ENVELOPE_VERSION, 'wrappers': wrappers}


def unlock_folder_key(folder_id: str, envelope: dict[str, Any], *, method: str, passphrase: str | None = None) -> bytes:
    entropy = _folder_entropy(folder_id)
    if not isinstance(envelope, dict) or envelope.get('version') != ENVELOPE_VERSION or not isinstance(envelope.get('wrappers'), dict):
        raise ValueError('Unsupported private-folder key envelope.')
    wrappers = envelope['wrappers']
    try:
        if method == 'dpapi' and 'dpapi' in wrappers:
            key = _dpapi_unprotect(_unb64(wrappers['dpapi'], max_bytes=4096), entropy)
        elif method == 'passphrase' and 'passphrase' in wrappers:
            if passphrase is None:
                raise ValueError('Enter the folder passphrase to unlock this folder.')
            wrapper = wrappers['passphrase']
            if not isinstance(wrapper, dict) or wrapper.get('kdf') != {'name': 'scrypt', 'n': KDF_N, 'r': KDF_R, 'p': KDF_P}:
                raise ValueError('Unsupported folder passphrase key derivation settings.')
            salt = _unb64(wrapper.get('salt'), max_bytes=SALT_BYTES)
            nonce = _unb64(wrapper.get('nonce'), max_bytes=NONCE_BYTES)
            wrapped = _unb64(wrapper.get('wrapped_key'), max_bytes=256)
            if len(salt) != SALT_BYTES or len(nonce) != NONCE_BYTES:
                raise ValueError('Invalid private-folder key envelope.')
            key = AESGCM(_passphrase_key(passphrase, salt)).decrypt(nonce, wrapped, entropy)
        else:
            raise ValueError('This private folder is not protected by the selected unlock method.')
    except InvalidTag as exc:
        raise ValueError('Folder passphrase is incorrect or the key envelope was changed.') from exc
    if len(key) != KEY_BYTES:
        raise ValueError('Private-folder key has an invalid length.')
    return key


def seal(folder_id: str, record_id: str, plaintext: bytes, key: bytes) -> str:
    """Encrypt a field with folder and record binding to prevent row swapping."""
    if not isinstance(key, bytes) or len(key) != KEY_BYTES or not isinstance(plaintext, bytes):
        raise ValueError('Invalid private-folder plaintext or key.')
    # Keep the ciphertext accepted by unseal within its encoded input bound.
    if len(plaintext) > MAX_PRIVATE_VALUE_BYTES - NONCE_BYTES - 16:
        raise ValueError('Private-folder value exceeds the 16 MiB limit.')
    entropy = _folder_entropy(folder_id)
    if not isinstance(record_id, str) or not record_id or len(record_id) > 128:
        raise ValueError('Invalid private record ID.')
    nonce = os.urandom(NONCE_BYTES)
    aad = entropy + b':' + record_id.encode('utf-8')
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, aad)
    return 'v1.' + _b64(nonce + ciphertext)


def unseal(folder_id: str, record_id: str, ciphertext: str, key: bytes) -> bytes:
    if not isinstance(key, bytes) or len(key) != KEY_BYTES or not isinstance(ciphertext, str) or not ciphertext.startswith('v1.'):
        raise ValueError('Invalid encrypted private-folder value.')
    entropy = _folder_entropy(folder_id)
    if not isinstance(record_id, str) or not record_id or len(record_id) > 128:
        raise ValueError('Invalid private record ID.')
    raw = _unb64(ciphertext[3:], max_bytes=16 * 1024 * 1024)
    if len(raw) < NONCE_BYTES + 16 or len(raw) > MAX_PRIVATE_VALUE_BYTES:
        raise ValueError('Invalid encrypted private-folder value.')
    try:
        return AESGCM(key).decrypt(raw[:NONCE_BYTES], raw[NONCE_BYTES:], entropy + b':' + record_id.encode('utf-8'))
    except InvalidTag as exc:
        raise ValueError('Encrypted private-folder value failed authentication.') from exc


def seal_attachment(folder_id: str, attachment_id: str, plaintext: bytes, key: bytes) -> bytes:
    """Encrypt managed attachment bytes with folder-bound authenticated data.

    The binary envelope has an explicit version marker and is bound to both the
    protected folder and stable attachment ID. Callers still must enforce that
    the requested attachment is linked to a chat in this folder and must not
    expose or index private attachment metadata as though it were encrypted.
    """
    if not isinstance(key, bytes) or len(key) != KEY_BYTES or not isinstance(plaintext, bytes):
        raise ValueError('Invalid private-folder attachment or key.')
    if not plaintext or len(plaintext) > MAX_PRIVATE_ATTACHMENT_BYTES:
        raise ValueError('Private-folder attachment exceeds the 25 MB limit or is empty.')
    entropy = _folder_entropy(folder_id)
    if not isinstance(attachment_id, str) or not attachment_id or len(attachment_id) > 128:
        raise ValueError('Invalid private attachment ID.')
    aad = entropy + b':managed-attachment:v1:' + attachment_id.encode('utf-8')
    nonce = os.urandom(NONCE_BYTES)
    return PRIVATE_ATTACHMENT_MAGIC + nonce + AESGCM(key).encrypt(nonce, plaintext, aad)


def unseal_attachment(folder_id: str, attachment_id: str, ciphertext: bytes, key: bytes) -> bytes:
    """Authenticate and decrypt one folder-bound managed attachment payload."""
    if not isinstance(key, bytes) or len(key) != KEY_BYTES:
        raise ValueError('Invalid private-folder attachment or key.')
    if not isinstance(ciphertext, bytes) or not ciphertext.startswith(PRIVATE_ATTACHMENT_MAGIC):
        raise ValueError('Invalid private-folder attachment envelope.')
    if len(ciphertext) < len(PRIVATE_ATTACHMENT_MAGIC) + NONCE_BYTES + 16 or len(ciphertext) > len(PRIVATE_ATTACHMENT_MAGIC) + NONCE_BYTES + MAX_PRIVATE_ATTACHMENT_BYTES + 16:
        raise ValueError('Invalid private-folder attachment envelope size.')
    entropy = _folder_entropy(folder_id)
    if not isinstance(attachment_id, str) or not attachment_id or len(attachment_id) > 128:
        raise ValueError('Invalid private attachment ID.')
    nonce_start = len(PRIVATE_ATTACHMENT_MAGIC)
    nonce = ciphertext[nonce_start:nonce_start + NONCE_BYTES]
    aad = entropy + b':managed-attachment:v1:' + attachment_id.encode('utf-8')
    try:
        plaintext = AESGCM(key).decrypt(nonce, ciphertext[nonce_start + NONCE_BYTES:], aad)
    except InvalidTag as exc:
        raise ValueError('Private-folder attachment failed authentication.') from exc
    if not plaintext or len(plaintext) > MAX_PRIVATE_ATTACHMENT_BYTES:
        raise ValueError('Private-folder attachment exceeds the 25 MB limit or is empty.')
    return plaintext


def envelope_json(envelope: dict[str, Any]) -> str:
    """Serialize a bounded envelope without ever including the plaintext key."""
    if not isinstance(envelope, dict) or envelope.get('version') != ENVELOPE_VERSION:
        raise ValueError('Unsupported private-folder key envelope.')
    encoded = json.dumps(envelope, separators=(',', ':'), sort_keys=True)
    if len(encoded) > 16_384:
        raise ValueError('Private-folder key envelope is too large.')
    return encoded


def cache_unlocked_key(folder_id: str, key: bytes, *, now: float | None = None) -> None:
    """Keep an unlocked key in process memory only, with a sliding TTL and cap."""
    _folder_entropy(folder_id)
    if not isinstance(key, bytes) or len(key) != KEY_BYTES:
        raise ValueError('Invalid private-folder key.')
    current = time.monotonic() if now is None else now
    with _CACHE_LOCK:
        for ident, (_, expires) in tuple(_UNLOCKED_KEYS.items()):
            if expires <= current:
                _UNLOCKED_KEYS.pop(ident, None)
        if folder_id not in _UNLOCKED_KEYS and len(_UNLOCKED_KEYS) >= MAX_UNLOCKED_FOLDERS:
            oldest = min(_UNLOCKED_KEYS, key=lambda ident: _UNLOCKED_KEYS[ident][1])
            _UNLOCKED_KEYS.pop(oldest, None)
        _UNLOCKED_KEYS[folder_id] = (bytes(key), current + KEY_CACHE_TTL_SECONDS)


def cached_unlocked_key(folder_id: str, *, now: float | None = None) -> bytes | None:
    _folder_entropy(folder_id)
    current = time.monotonic() if now is None else now
    with _CACHE_LOCK:
        cached = _UNLOCKED_KEYS.get(folder_id)
        if cached is None:
            return None
        key, expires = cached
        if expires <= current:
            _UNLOCKED_KEYS.pop(folder_id, None)
            return None
        _UNLOCKED_KEYS[folder_id] = (key, current + KEY_CACHE_TTL_SECONDS)
        return bytes(key)


def lock_folder(folder_id: str) -> None:
    _folder_entropy(folder_id)
    with _CACHE_LOCK:
        _UNLOCKED_KEYS.pop(folder_id, None)


def lock_all_folders() -> None:
    with _CACHE_LOCK:
        _UNLOCKED_KEYS.clear()

"""AES-256-GCM encryption for WeChat session keys stored in Redis.

Blob format stored at mini:sk:{mini_user_id}: 12-byte nonce || ciphertext||tag.
A fresh random nonce is generated on every write, so the ciphertext differs
each time even for the same plaintext.
"""
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_BYTES = 12


def encrypt_session_key(key_32: bytes, plaintext: str) -> bytes:
    aes = AESGCM(key_32)
    nonce = os.urandom(NONCE_BYTES)
    return nonce + aes.encrypt(nonce, plaintext.encode("utf-8"), None)


def decrypt_session_key(key_32: bytes, blob: bytes) -> str:
    nonce, ciphertext = blob[:NONCE_BYTES], blob[NONCE_BYTES:]
    return AESGCM(key_32).decrypt(nonce, ciphertext, None).decode("utf-8")

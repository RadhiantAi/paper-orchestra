"""Versioned recovery envelopes: legacy Fernet and streamed AES-256-GCM."""

import base64
import os
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.exceptions import InvalidTag

STREAM_MAGIC = b"PAPER-RECOVERY-ENC-2\n"
MAX_STREAM = 2 * 1024**3 + 32 * 1024**2
CHUNK = 1024**2

MAGIC = b"PAPER-RECOVERY-ENC-1\n"
MAX_PLAINTEXT = 128 * 1024**2
MAX_ENVELOPE = (MAX_PLAINTEXT + 128) * 4 // 3 + 128


def _key(password, salt):
    if not isinstance(password, str) or not 12 <= len(password) <= 1024:
        raise ValueError("Use a passphrase of 12 to 1,024 characters.")
    return Argon2id(
        salt=salt, length=32, iterations=3, lanes=4, memory_cost=2**16
    ).derive(password.encode("utf-8"))


def _fernet(password, salt):
    return Fernet(base64.urlsafe_b64encode(_key(password, salt)))


def encrypt_archive(blob, password):
    if len(blob) > MAX_PLAINTEXT:
        raise ValueError("Encrypted exports are limited to a 128 MiB ZIP payload.")
    salt = os.urandom(16)
    return MAGIC + salt + _fernet(password, salt).encrypt(blob)


def decrypt_archive(envelope, password):
    if len(envelope) > MAX_ENVELOPE or not envelope.startswith(MAGIC):
        raise ValueError("Unsupported or oversized encrypted recovery archive.")
    salt = envelope[len(MAGIC) : len(MAGIC) + 16]
    if len(salt) != 16:
        raise ValueError("Truncated encrypted recovery archive.")
    try:
        blob = _fernet(password, salt).decrypt(envelope[len(MAGIC) + 16 :])
    except InvalidToken:
        raise ValueError("Incorrect passphrase or damaged encrypted archive.") from None
    if len(blob) > MAX_PLAINTEXT:
        raise ValueError("Encrypted archive exceeds the payload limit.")
    return blob


def encrypt_stream(source, destination, password):
    """Write a v2 envelope with an authenticated header and final GCM tag."""
    salt, nonce = os.urandom(16), os.urandom(12)
    header = STREAM_MAGIC + salt + nonce
    encryptor = Cipher(
        algorithms.AES(_key(password, salt)), modes.GCM(nonce)
    ).encryptor()
    encryptor.authenticate_additional_data(header)
    destination.write(header)
    total = 0
    while block := source.read(CHUNK):
        total += len(block)
        if total > MAX_STREAM:
            raise ValueError("Encrypted archive exceeds the payload limit.")
        destination.write(encryptor.update(block))
    destination.write(encryptor.finalize())
    destination.write(encryptor.tag)


def decrypt_stream(source, destination, password):
    """Authenticate completely before the caller may inspect temporary plaintext."""
    source.seek(0, 2)
    size = source.tell()
    source.seek(0)
    magic = source.read(len(MAGIC))
    if magic == MAGIC:
        if size > MAX_ENVELOPE:
            raise ValueError("Encrypted archive exceeds the size limit.")
        source.seek(0)
        destination.write(decrypt_archive(source.read(MAX_ENVELOPE + 1), password))
        destination.seek(0)
        return
    header_size = len(STREAM_MAGIC) + 28
    if (
        magic != STREAM_MAGIC
        or not header_size + 16 <= size <= header_size + 16 + MAX_STREAM
    ):
        raise ValueError("Unsupported or truncated encrypted recovery archive.")
    header = magic + source.read(28)
    salt, nonce = header[len(magic) : len(magic) + 16], header[-12:]
    source.seek(-16, 2)
    tag = source.read(16)
    source.seek(header_size)
    decryptor = Cipher(
        algorithms.AES(_key(password, salt)), modes.GCM(nonce, tag)
    ).decryptor()
    decryptor.authenticate_additional_data(header)
    remaining = size - header_size - 16
    try:
        while remaining:
            block = source.read(min(CHUNK, remaining))
            if not block:
                raise ValueError("Truncated encrypted recovery archive.")
            remaining -= len(block)
            destination.write(decryptor.update(block))
        destination.write(decryptor.finalize())
    except (InvalidTag, ValueError):
        destination.seek(0)
        destination.truncate()
        raise ValueError("Incorrect passphrase or damaged encrypted archive.") from None
    destination.seek(0)

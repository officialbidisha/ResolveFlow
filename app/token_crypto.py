"""Encryption at rest for the GitHub OAuth tokens in the `sessions` table.

Fernet (authenticated encryption, from `cryptography`) through MultiFernet,
so keys can rotate: TOKEN_ENCRYPTION_KEYS is a comma-separated list, the
first key encrypts and every key can decrypt.

Stored values are "fernet:<token>". The prefix is what tells an encrypted
row apart from a plaintext one written before this module existed, so
app/db.py can delete the latter without guessing.

Nothing here puts a key or a token into an exception message or a log line.
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

KEYS_ENV_VAR = "TOKEN_ENCRYPTION_KEYS"
ENCRYPTED_PREFIX = "fernet:"

_HOW_TO_GENERATE = (
    'Generate a key with: uv run python -c "from cryptography.fernet import Fernet; '
    'print(Fernet.generate_key().decode())"'
)


def load_cipher(raw_keys: str | None) -> MultiFernet:
    """Builds the cipher from the env var's value, or raises RuntimeError.

    There is deliberately no fallback: without a usable key the app must not
    start, because the only alternative would be storing plaintext.
    """
    keys = [key.strip() for key in (raw_keys or "").split(",")]
    if not any(keys):
        raise RuntimeError(f"{KEYS_ENV_VAR} is not set. {_HOW_TO_GENERATE}")
    fernets = []
    for position, key in enumerate(keys, start=1):
        try:
            fernets.append(Fernet(key))
        except ValueError:
            # `from None`: keep the key material out of the traceback.
            raise RuntimeError(
                f"{KEYS_ENV_VAR}: key {position} of {len(keys)} is not a valid Fernet key "
                f"(32 url-safe base64-encoded bytes). {_HOW_TO_GENERATE}"
            ) from None
    return MultiFernet(fernets)


def encrypt_token(cipher: MultiFernet, token: str) -> str:
    return ENCRYPTED_PREFIX + cipher.encrypt(token.encode()).decode()


def decrypt_token(cipher: MultiFernet, stored: str) -> str | None:
    """Returns the token, or None if `stored` is not something one of our keys
    encrypted (plaintext, unknown key, tampered). Never returns `stored`."""
    if not stored.startswith(ENCRYPTED_PREFIX):
        return None
    try:
        return cipher.decrypt(stored.removeprefix(ENCRYPTED_PREFIX)).decode()
    except InvalidToken:
        return None

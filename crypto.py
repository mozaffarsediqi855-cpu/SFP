"""
license/crypto.py

Cryptographic core for the offline license activation system.

Handles:
    - RSA-4096 key loading (public and private)
    - RSA-PSS digital signatures with SHA-256
    - AES-256-GCM symmetric encryption/decryption
    - Key derivation from HWID + App Secret using PBKDF2-HMAC-SHA256

All operations are side-effect free and raise typed exceptions on failure.
No secrets are hardcoded inside this module.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import os
from pathlib import Path
from typing import Dict, Union

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

logger = logging.getLogger(__name__)


# -----------------------------------------------------------------------------
# Custom Exceptions
# -----------------------------------------------------------------------------


class CryptoError(Exception):
    """Base exception for all cryptographic failures."""


class KeyLoadError(CryptoError):
    """Raised when a PEM key cannot be loaded from disk."""


class SignatureError(CryptoError):
    """Raised when digital signature verification fails."""


class EncryptionError(CryptoError):
    """Raised when symmetric encryption fails."""


class DecryptionError(CryptoError):
    """Raised when symmetric decryption fails (bad key, tampered data, etc.)."""


# -----------------------------------------------------------------------------
# RSA Key Management
# -----------------------------------------------------------------------------


def load_public_key(path: Union[str, Path]) -> rsa.RSAPublicKey:
    """Load an RSA public key from a PEM file.

    Args:
        path: Filesystem path to the public key PEM file. For PyInstaller
            compatibility, resolve the path in the caller using a resource
            resolver before passing it here.

    Returns:
        An RSAPublicKey instance (4096-bit expected).

    Raises:
        KeyLoadError: If the file is missing, unreadable, or malformed.
    """
    path = Path(path)
    logger.debug("Loading public key from: %s", path.resolve())

    try:
        with path.open("rb") as f:
            pem_data = f.read()
        public_key = serialization.load_pem_public_key(
            pem_data, backend=default_backend()
        )
    except FileNotFoundError as exc:
        raise KeyLoadError(f"Public key file not found: {path}") from exc
    except (ValueError, TypeError) as exc:
        raise KeyLoadError(f"Invalid public key format: {exc}") from exc

    if public_key.key_size < 4096:
        logger.warning(
            "Public key size is %d bits; 4096+ recommended", public_key.key_size
        )

    logger.debug("Public key loaded successfully (%d bits)", public_key.key_size)
    return public_key


def load_private_key(
    path: Union[str, Path],
    password: Union[str, bytes, None] = None,
) -> rsa.RSAPrivateKey:
    """Load an RSA private key from a PEM file.

    Args:
        path: Filesystem path to the private key PEM file.
        password: Optional password if the PEM is encrypted.

    Returns:
        An RSAPrivateKey instance.

    Raises:
        KeyLoadError: If the file is missing, unreadable, or password is wrong.
    """
    path = Path(path)
    logger.debug("Loading private key from: %s", path.resolve())

    if isinstance(password, str):
        password = password.encode("utf-8")

    try:
        with path.open("rb") as f:
            pem_data = f.read()
        private_key = serialization.load_pem_private_key(
            pem_data, password=password, backend=default_backend()
        )
    except FileNotFoundError as exc:
        raise KeyLoadError(f"Private key file not found: {path}") from exc
    except (ValueError, TypeError) as exc:
        raise KeyLoadError(f"Invalid private key format: {exc}") from exc

    if private_key.key_size < 4096:
        logger.warning(
            "Private key size is %d bits; 4096+ recommended", private_key.key_size
        )

    logger.debug("Private key loaded successfully (%d bits)", private_key.key_size)
    return private_key


# -----------------------------------------------------------------------------
# Digital Signatures (RSA-PSS + SHA-256)
# -----------------------------------------------------------------------------


def sign_data(data: bytes, private_key: rsa.RSAPrivateKey) -> bytes:
    """Sign arbitrary data using RSA-PSS with SHA-256.

    Args:
        data: Raw bytes to sign.
        private_key: A loaded RSAPrivateKey (4096-bit).

    Returns:
        The digital signature as raw bytes.

    Raises:
        SignatureError: If the signing operation fails.
    """
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")

    logger.debug("Signing %d bytes of data", len(data))

    try:
        signature = private_key.sign(
            data,
            padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.MAX_LENGTH,
            ),
            hashes.SHA256(),
        )
    except Exception as exc:
        raise SignatureError(f"Failed to sign data: {exc}") from exc

    logger.debug("Signature created (%d bytes)", len(signature))
    return signature


def verify_signature(
    data: bytes,
    signature: bytes,
    public_key: rsa.RSAPublicKey,
) -> bool:
    """Verify an RSA-PSS signature against data using SHA-256.

    Args:
        data: The original raw bytes that were signed.
        signature: The signature bytes to verify.
        public_key: A loaded RSAPublicKey matching the private signer.

    Returns:
        True if the signature is valid, False otherwise.

    Raises:
        TypeError: If inputs are not bytes.
    """
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")
    if not isinstance(signature, bytes):
        raise TypeError("signature must be bytes")

    logger.debug("Verifying signature on %d bytes of data", len(data))

    try:
        public_key.verify(
            signature,
            data,
            padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.MAX_LENGTH,
            ),
            hashes.SHA256(),
        )
        logger.debug("Signature verified successfully")
        return True
    except InvalidSignature:
        logger.warning("Signature verification failed: invalid signature")
        return False
    except Exception as exc:
        logger.error("Unexpected error during signature verification: %s", exc)
        return False


# -----------------------------------------------------------------------------
# Symmetric Encryption (AES-256-GCM)
# -----------------------------------------------------------------------------


def derive_aes_key(hwid: str, app_secret: str, salt: bytes) -> bytes:
    """Derive a 256-bit AES key from HWID and App Secret using PBKDF2.

    The key derivation combines both the hardware fingerprint (HWID) and a
    static application secret known only to the developer. This ensures that
    even if an attacker knows the HWID, they cannot derive the AES key
    without the secret.

    Args:
        hwid: The hardware ID string of the target machine.
        app_secret: A static secret string embedded in the application
            (stored in constants.py on the customer side). Must be kept
            confidential.
        salt: A fixed salt value (public, stored in constants.py).

    Returns:
        A 32-byte key suitable for AES-256.

    Raises:
        ValueError: If hwid or app_secret is empty.
    """
    if not hwid:
        raise ValueError("hwid must not be empty")
    if not app_secret:
        raise ValueError("app_secret must not be empty")

    # Combine HWID and secret to strengthen key material
    key_material = f"{hwid}:{app_secret}".encode("utf-8")

    key = hashlib.pbkdf2_hmac(
        "sha256",
        key_material,
        salt,
        iterations=100_000,
        dklen=32,
    )
    return key


def encrypt_payload(
    plaintext: bytes,
    hwid: str,
    app_secret: str,
    salt: bytes,
) -> Dict[str, str]:
    """Encrypt data using AES-256-GCM with a key derived from HWID + Secret.

    The returned dictionary is JSON-serializable and contains Base64
    encoded ciphertext and nonce.

    Args:
        plaintext: Raw bytes to encrypt.
        hwid: Hardware ID used to derive the encryption key.
        app_secret: Static application secret for key derivation.
        salt: Salt for PBKDF2 key derivation.

    Returns:
        A dict with keys: ``ciphertext`` (str), ``nonce`` (str).

    Raises:
        EncryptionError: If encryption fails for any reason.
    """
    if not isinstance(plaintext, bytes):
        raise TypeError("plaintext must be bytes")

    try:
        key = derive_aes_key(hwid, app_secret, salt)
        nonce = os.urandom(12)  # 96-bit IV for GCM
        aesgcm = AESGCM(key)
        ciphertext = aesgcm.encrypt(nonce, plaintext, None)
    except Exception as exc:
        raise EncryptionError(f"AES-GCM encryption failed: {exc}") from exc

    result = {
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
    }

    logger.debug(
        "Encrypted %d bytes -> %d bytes ciphertext", len(plaintext), len(ciphertext)
    )
    return result


def decrypt_payload(
    payload: Dict[str, str],
    hwid: str,
    app_secret: str,
    salt: bytes,
) -> bytes:
    """Decrypt AES-256-GCM data using a key derived from HWID + Secret.

    Args:
        payload: Dictionary containing Base64 ``ciphertext`` and ``nonce``.
        hwid: Hardware ID used to derive the decryption key.
        app_secret: Static application secret for key derivation.
        salt: Salt for PBKDF2 key derivation.

    Returns:
        The decrypted plaintext as raw bytes.

    Raises:
        DecryptionError: If decryption fails (wrong HWID/secret, tampered data).
    """
    try:
        key = derive_aes_key(hwid, app_secret, salt)
        nonce = base64.b64decode(payload["nonce"])
        ciphertext = base64.b64decode(payload["ciphertext"])
        aesgcm = AESGCM(key)
        plaintext = aesgcm.decrypt(nonce, ciphertext, None)
    except KeyError as exc:
        raise DecryptionError(f"Missing key in payload: {exc}") from exc
    except Exception as exc:
        raise DecryptionError(f"AES-GCM decryption failed: {exc}") from exc

    logger.debug(
        "Decrypted %d bytes ciphertext -> %d bytes plaintext",
        len(ciphertext),
        len(plaintext),
    )
    return plaintext


# -----------------------------------------------------------------------------
# Utility Helpers
# -----------------------------------------------------------------------------


def sha256_digest(data: bytes) -> bytes:
    """Compute the raw SHA-256 digest of data.

    Args:
        data: Raw bytes to hash.

    Returns:
        32-byte digest.
    """
    return hashlib.sha256(data).digest()


def sha256_hex(data: bytes) -> str:
    """Compute the hex-encoded SHA-256 digest of data.

    Args:
        data: Raw bytes to hash.

    Returns:
        64-character hex string.
    """
    return hashlib.sha256(data).hexdigest()

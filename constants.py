"""
license/constants.py

Shared constants for the offline license activation system.

WARNING: These values must be kept IDENTICAL on both the developer
(generator) side and the customer (validator) side. Changing any value
after deployment will invalidate all existing licenses.

The APP_SECRET is not a cryptographic key. It is an additional entropy
source combined with the HWID during AES key derivation. Keep it
confidential but do not treat it as a high-entropy secret.
"""

from __future__ import annotations

# -----------------------------------------------------------------------------
# Key Derivation
# -----------------------------------------------------------------------------

# PBKDF2 salt for AES key derivation. Public value, not a secret.
# Must be identical in generator and validator.
PBKDF2_SALT: bytes = b"ExOfMgmSys_Salt_2026_v1_A7X9K2"

# Static application secret used alongside HWID for AES key derivation.
# This adds entropy beyond the hardware fingerprint.
# Keep confidential. Must be identical on both sides.
APP_SECRET: str = "ExOfMgmSys_AppSecret_2026_v1_QWERTY"

# -----------------------------------------------------------------------------
# License File
# -----------------------------------------------------------------------------

# Name of the license file stored on the customer machine.
LICENSE_FILENAME: str = "license.dat"

# License format version for future compatibility checks.
LICENSE_VERSION: int = 1

# -----------------------------------------------------------------------------
# Cryptography
# -----------------------------------------------------------------------------

# RSA key size in bits.
RSA_KEY_SIZE: int = 4096

# -----------------------------------------------------------------------------
# Paths (Customer Side)
# -----------------------------------------------------------------------------

# Directory name for license storage relative to application root.
LICENSE_DIR: str = "license"

from __future__ import annotations

import base64
import json
import logging
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum, auto
from pathlib import Path
from typing import Any, Dict, Optional

from license import constants as lic_const
from license import crypto
from license import hwid
from license import storage

logger = logging.getLogger(__name__)

# Developer HWID whitelist — bypasses license check on this machine only.
_DEV_HWID = "a22918dc6f7be3228ad783cd47a90bee46c04370f70b8a1f778d23e9f1dc3537"


# -----------------------------------------------------------------------------
# Enums & Dataclasses
# -----------------------------------------------------------------------------


class ValidationStatus(Enum):
    """Enumeration of possible license validation outcomes."""

    VALID = auto()
    FILE_NOT_FOUND = auto()
    FILE_CORRUPT = auto()
    SIGNATURE_INVALID = auto()
    DECRYPTION_FAILED = auto()
    HWID_MISMATCH = auto()
    EXPIRED = auto()
    STRUCTURE_INVALID = auto()
    VERSION_MISMATCH = auto()
    HARDWARE_UNREACHABLE = auto()


@dataclass(frozen=True)
class LicenseInfo:
    version: int
    customer: str
    phone: str
    company: str
    license_type: str
    issue_date: date
    expire_date: Optional[date]
    device_id: str


@dataclass(frozen=True)
class ValidationResult:
    status: ValidationStatus
    is_valid: bool
    message: str
    license_info: Optional[LicenseInfo] = None


# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------


def _load_public_key() -> crypto.rsa.RSAPublicKey:
    key_path = Path(__file__).resolve().with_name("public.pem")
    logger.debug("Loading public key from: %s", key_path)
    return crypto.load_public_key(key_path)


def _parse_date(raw: str) -> date:
    return datetime.strptime(raw, "%Y-%m-%d").date()


def _developer_result(current_hwid: str) -> ValidationResult:
    logger.info("Developer mode activated for HWID: %s...", current_hwid[:16])
    return ValidationResult(
        status=ValidationStatus.VALID,
        is_valid=True,
        message="Developer mode: License is valid and active.",
        license_info=LicenseInfo(
            version=lic_const.LICENSE_VERSION,
            customer="Developer",
            phone="",
            company="Developer",
            license_type="Developer",
            issue_date=date.today(),
            expire_date=None,
            device_id=current_hwid,
        ),
    )


# -----------------------------------------------------------------------------
# Core Validation
# -----------------------------------------------------------------------------


def validate_license(
    license_path: Optional[str] = None,
) -> ValidationResult:
    """Perform full validation of the license file."""
    logger.info("Starting license validation...")

    try:
        current_hwid = hwid.get_hwid()
    except hwid.HWIDError as exc:
        logger.error("Failed to query hardware ID: %s", exc)
        return ValidationResult(
            status=ValidationStatus.HARDWARE_UNREACHABLE,
            is_valid=False,
            message="Unable to read hardware information. "
            "Please ensure you are running on a physical Windows machine.",
        )

    if current_hwid == _DEV_HWID:
        return _developer_result(current_hwid)

    try:
        if license_path:
            raw_data = storage.read_license(license_path)
        else:
            raw_data = storage.read_license()
    except storage.LicenseNotFoundError:
        logger.warning("License file not found.")
        return ValidationResult(
            status=ValidationStatus.FILE_NOT_FOUND,
            is_valid=False,
            message="No license found. Please activate your copy.",
        )
    except storage.LicenseReadError as exc:
        logger.warning("License file unreadable: %s", exc)
        return ValidationResult(
            status=ValidationStatus.FILE_CORRUPT,
            is_valid=False,
            message="The license file is damaged or unreadable. "
            "Please request a new license.",
        )

    required_top_keys = {"version", "payload", "signature"}
    if not required_top_keys.issubset(raw_data.keys()):
        missing = required_top_keys - raw_data.keys()
        logger.warning("License structure invalid. Missing keys: %s", missing)
        return ValidationResult(
            status=ValidationStatus.STRUCTURE_INVALID,
            is_valid=False,
            message="The license file is missing required data. "
            "Please request a new license.",
        )

    file_version = raw_data.get("version")
    if file_version != lic_const.LICENSE_VERSION:
        logger.warning(
            "License version mismatch: file=%s, expected=%s",
            file_version,
            lic_const.LICENSE_VERSION,
        )
        return ValidationResult(
            status=ValidationStatus.VERSION_MISMATCH,
            is_valid=False,
            message=f"License version mismatch. "
            f"Expected v{lic_const.LICENSE_VERSION}, got v{file_version}.",
        )

    try:
        public_key = _load_public_key()
    except crypto.KeyLoadError as exc:
        logger.error("Failed to load public key: %s", exc)
        return ValidationResult(
            status=ValidationStatus.STRUCTURE_INVALID,
            is_valid=False,
            message="Application public key is missing or damaged. "
            "Please reinstall the software.",
        )

    payload_dict = raw_data["payload"]
    signature_b64 = raw_data["signature"]

    if not isinstance(payload_dict, dict) or not isinstance(signature_b64, str):
        logger.warning("License payload or signature has wrong type.")
        return ValidationResult(
            status=ValidationStatus.STRUCTURE_INVALID,
            is_valid=False,
            message="The license file has an invalid internal structure.",
        )

    try:
        plaintext_bytes = crypto.decrypt_payload(
            payload_dict,
            current_hwid,
            lic_const.APP_SECRET,
            lic_const.PBKDF2_SALT,
        )
    except crypto.DecryptionError as exc:
        logger.warning("License decryption failed: %s", exc)
        return ValidationResult(
            status=ValidationStatus.DECRYPTION_FAILED,
            is_valid=False,
            message="License decryption failed. "
            "This license may be for a different machine or has been tampered with.",
        )

    try:
        signature_bytes = base64.b64decode(signature_b64)
    except Exception as exc:
        logger.warning("Invalid signature encoding: %s", exc)
        return ValidationResult(
            status=ValidationStatus.SIGNATURE_INVALID,
            is_valid=False,
            message="The license signature is malformed. "
            "Please request a new license.",
        )

    sig_valid = crypto.verify_signature(plaintext_bytes, signature_bytes, public_key)
    if not sig_valid:
        logger.warning("RSA signature verification failed.")
        return ValidationResult(
            status=ValidationStatus.SIGNATURE_INVALID,
            is_valid=False,
            message="The license signature is invalid. "
            "The license file may have been modified or is counterfeit.",
        )

    try:
        license_data = json.loads(plaintext_bytes.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        logger.warning("Failed to parse decrypted license JSON: %s", exc)
        return ValidationResult(
            status=ValidationStatus.STRUCTURE_INVALID,
            is_valid=False,
            message="The decrypted license data is corrupted.",
        )

    required_fields = {
        "version",
        "customer",
        "phone",
        "company",
        "license_type",
        "issue_date",
        "device_id",
    }
    if not required_fields.issubset(license_data.keys()):
        missing = required_fields - license_data.keys()
        logger.warning("Decrypted license missing fields: %s", missing)
        return ValidationResult(
            status=ValidationStatus.STRUCTURE_INVALID,
            is_valid=False,
            message="The license is missing required information.",
        )

    stored_device_id = license_data["device_id"]
    if stored_device_id != current_hwid:
        logger.warning(
            "HWID mismatch: stored=%s... current=%s...",
            stored_device_id[:16],
            current_hwid[:16],
        )
        return ValidationResult(
            status=ValidationStatus.HWID_MISMATCH,
            is_valid=False,
            message="This license is registered to a different device. "
            "Please activate on the original machine or request a transfer.",
        )

    expire_raw = license_data.get("expire_date")
    expire_date: Optional[date] = None

    if expire_raw is not None:
        try:
            expire_date = _parse_date(expire_raw)
        except ValueError as exc:
            logger.warning("Invalid expiration date format: %s", exc)
            return ValidationResult(
                status=ValidationStatus.STRUCTURE_INVALID,
                is_valid=False,
                message="The license contains an invalid expiration date.",
            )

        if expire_date < date.today():
            logger.warning(
                "License expired on %s (today is %s)",
                expire_date,
                date.today(),
            )
            return ValidationResult(
                status=ValidationStatus.EXPIRED,
                is_valid=False,
                message=f"Your license expired on {expire_date}. "
                f"Please renew to continue using the software.",
            )

    try:
        issue_date = _parse_date(license_data["issue_date"])
    except ValueError as exc:
        logger.warning("Invalid issue date format: %s", exc)
        return ValidationResult(
            status=ValidationStatus.STRUCTURE_INVALID,
            is_valid=False,
            message="The license contains an invalid issue date.",
        )

    license_info = LicenseInfo(
        version=license_data["version"],
        customer=license_data["customer"],
        phone=license_data["phone"],
        company=license_data["company"],
        license_type=license_data["license_type"],
        issue_date=issue_date,
        expire_date=expire_date,
        device_id=stored_device_id,
    )

    logger.info(
        "License validated successfully for %s (%s)",
        license_info.customer,
        license_info.license_type,
    )

    return ValidationResult(
        status=ValidationStatus.VALID,
        is_valid=True,
        message="License is valid and active.",
        license_info=license_info,
    )

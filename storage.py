"""
license/storage.py

License file storage and I/O management.

Handles reading, writing, and path resolution for ``license.dat``
on the customer machine. All paths are resolved relative to the
running application directory, with full support for PyInstaller
bundled executables.

In a PyInstaller bundle, the application code is extracted to a
temporary directory (``sys._MEIPASS``). License data must be stored
alongside the actual ``.exe``, not inside the temporary bundle.
This module detects the execution context and resolves the correct
base directory accordingly.

All operations are atomic where possible and raise typed exceptions
on failure.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Union

logger = logging.getLogger(__name__)


# -----------------------------------------------------------------------------
# Custom Exceptions
# -----------------------------------------------------------------------------


class StorageError(Exception):
    """Base exception for license storage failures."""


class LicenseNotFoundError(StorageError):
    """Raised when the license file does not exist."""


class LicenseReadError(StorageError):
    """Raised when the license file cannot be read or parsed."""


class LicenseWriteError(StorageError):
    """Raised when the license file cannot be written."""


class LicenseDeleteError(StorageError):
    """Raised when the license file cannot be deleted."""


# -----------------------------------------------------------------------------
# Path Resolution
# -----------------------------------------------------------------------------


def detect_base_dir() -> Path:
    """Detect the application's base directory.

    When running as a PyInstaller bundled executable, this returns
the directory containing the ``.exe`` file. When running as a normal
Python script, it returns the directory containing the project root.

    Returns:
        A ``Path`` pointing to the directory where ``license.dat``
        and other runtime data should reside.

    Raises:
        StorageError: If the base directory cannot be determined.
    """
    # PyInstaller sets sys._MEIPASS to the temporary extraction folder.
    # The actual EXE path is in sys.executable.
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        # Running inside a PyInstaller bundle
        exe_path = Path(sys.executable).resolve()
        base_dir = exe_path.parent
        logger.debug("PyInstaller mode detected. Base dir: %s", base_dir)
        return base_dir

    # Normal Python execution (development or script mode)
    # Walk up from this file to find the project root
    try:
        this_file = Path(__file__).resolve()
        # license/storage.py -> project root
        base_dir = this_file.parent.parent
    except NameError:
        # __file__ may not be defined in some embedded contexts
        base_dir = Path.cwd()

    logger.debug("Script mode detected. Base dir: %s", base_dir)
    return base_dir


def get_license_path(filename: str = "license.dat") -> Path:
    """Resolve the full filesystem path to the license file.

    The file is always placed in the application's base directory,
    regardless of whether the app is running as a script or a bundled
    executable.

    Args:
        filename: Name of the license file. Defaults to ``license.dat``.

    Returns:
        Absolute ``Path`` to the license file.
    """
    base_dir = detect_base_dir()
    return base_dir / filename


# -----------------------------------------------------------------------------
# Read Operations
# -----------------------------------------------------------------------------


def license_exists(filename: str = "license.dat") -> bool:
    """Check whether the license file exists on disk.

    Args:
        filename: Name of the license file to check.

    Returns:
        True if the file exists and is a regular file, False otherwise.
    """
    path = get_license_path(filename)
    exists = path.is_file()
    logger.debug("License file exists check: %s -> %s", path, exists)
    return exists


def read_license(filename: str = "license.dat") -> Dict[str, Any]:
    """Read and parse the license file from disk.

    The file is expected to contain a JSON object with the standard
    license structure (version, payload, signature).

    Args:
        filename: Name of the license file to read.

    Returns:
        The parsed license data as a dictionary.

    Raises:
        LicenseNotFoundError: If the file does not exist.
        LicenseReadError: If the file cannot be read or is not valid JSON.
    """
    path = get_license_path(filename)
    logger.info("Reading license file: %s", path)

    if not path.exists():
        raise LicenseNotFoundError(f"License file not found: {path}")

    if not path.is_file():
        raise LicenseReadError(f"License path is not a file: {path}")

    try:
        with path.open("r", encoding="utf-8") as f:
            raw_text = f.read()
    except PermissionError as exc:
        raise LicenseReadError(
            f"Permission denied reading license file: {path}"
        ) from exc
    except OSError as exc:
        raise LicenseReadError(
            f"OS error reading license file: {exc}"
        ) from exc

    if not raw_text.strip():
        raise LicenseReadError("License file is empty.")

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise LicenseReadError(
            f"License file contains invalid JSON: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise LicenseReadError(
            f"License file must contain a JSON object, got {type(data).__name__}"
        )

    logger.info("License file read successfully (%d keys)", len(data))
    return data


# -----------------------------------------------------------------------------
# Write Operations
# -----------------------------------------------------------------------------


def write_license(
    data: Dict[str, Any],
    filename: str = "license.dat",
    indent: Optional[int] = 2,
) -> Path:
    """Serialize and write the license data to disk.

    The data is written as formatted JSON. The parent directory is
created automatically if it does not exist.

    Args:
        data: The license dictionary to serialize.
        filename: Name of the license file to write.
        indent: JSON indentation level. Use ``None`` for compact output.

    Returns:
        The ``Path`` to the written file.

    Raises:
        LicenseWriteError: If the file cannot be written.
        TypeError: If ``data`` is not a dictionary.
    """
    if not isinstance(data, dict):
        raise TypeError(f"data must be a dict, got {type(data).__name__}")

    path = get_license_path(filename)
    logger.info("Writing license file: %s", path)

    try:
        # Ensure parent directory exists
        path.parent.mkdir(parents=True, exist_ok=True)

        # Write atomically using a temporary file to avoid corruption
        temp_path = path.with_suffix(".tmp")
        json_str = json.dumps(data, ensure_ascii=False, indent=indent)

        with temp_path.open("w", encoding="utf-8") as f:
            f.write(json_str)
            f.flush()
            os.fsync(f.fileno())

        # Atomic rename
        temp_path.replace(path)

    except PermissionError as exc:
        raise LicenseWriteError(
            f"Permission denied writing license file: {path}"
        ) from exc
    except OSError as exc:
        raise LicenseWriteError(
            f"OS error writing license file: {exc}"
        ) from exc

    logger.info("License file written successfully: %s", path)
    return path


# -----------------------------------------------------------------------------
# Delete Operations
# -----------------------------------------------------------------------------


def delete_license(filename: str = "license.dat") -> None:
    """Remove the license file from disk.

    Args:
        filename: Name of the license file to delete.

    Raises:
        LicenseNotFoundError: If the file does not exist.
        LicenseDeleteError: If the file cannot be deleted.
    """
    path = get_license_path(filename)
    logger.info("Deleting license file: %s", path)

    if not path.exists():
        raise LicenseNotFoundError(f"License file not found: {path}")

    try:
        path.unlink()
    except PermissionError as exc:
        raise LicenseDeleteError(
            f"Permission denied deleting license file: {path}"
        ) from exc
    except OSError as exc:
        raise LicenseDeleteError(
            f"OS error deleting license file: {exc}"
        ) from exc

    logger.info("License file deleted successfully.")


# -----------------------------------------------------------------------------
# Clipboard / Inline Input Helpers
# -----------------------------------------------------------------------------


def read_license_from_text(text: str) -> Dict[str, Any]:
    """Parse license data from a raw text string.

    This is used when the customer pastes a Base64-encoded or raw
    JSON license code directly into the activation window instead of
    using a file.

    Args:
        text: The raw license text (JSON or Base64-encoded JSON).

    Returns:
        The parsed license dictionary.

    Raises:
        LicenseReadError: If the text cannot be parsed as valid license data.
    """
    if not text or not text.strip():
        raise LicenseReadError("License text is empty.")

    cleaned = text.strip()

    # Try Base64 decoding first (for clipboard paste mode)
    try:
        decoded = base64.b64decode(cleaned, validate=True)
        json_text = decoded.decode("utf-8")
    except Exception:
        # Not Base64, treat as raw JSON
        json_text = cleaned

    try:
        data = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise LicenseReadError(
            f"License text is not valid JSON: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise LicenseReadError(
            f"License data must be a JSON object, got {type(data).__name__}"
        )

    logger.info("License text parsed successfully (%d keys)", len(data))
    return data


def write_license_from_text(
    text: str,
    filename: str = "license.dat",
) -> Path:
    """Parse license text and write it to the standard license file.

    This is a convenience wrapper that combines ``read_license_from_text``
    and ``write_license`` for the activation flow.

    Args:
        text: The raw license text (JSON or Base64-encoded JSON).
        filename: Target filename on disk.

    Returns:
        The ``Path`` to the written file.

    Raises:
        LicenseReadError: If the text cannot be parsed.
        LicenseWriteError: If the file cannot be written.
    """
    data = read_license_from_text(text)
    return write_license(data, filename=filename)

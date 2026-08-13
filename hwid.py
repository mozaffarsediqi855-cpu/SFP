"""
license/hwid.py

Hardware ID (HWID) generation module for Windows.

Generates a stable, unique hardware fingerprint by combining:
    - BIOS Serial Number
    - Motherboard Serial Number
    - CPU Processor ID

The MAC address is intentionally excluded to avoid issues with
virtual adapters, VPNs, and network interface changes.

All hardware queries are executed via PowerShell's ``Get-CimInstance``
through ``subprocess``, with a fallback to the legacy ``wmic`` command.
This deliberately avoids the ``wmi``/``pywin32`` (win32com) route: that
package relies on a COM "gen_py" cache that is not reliably available
inside a frozen PyInstaller EXE, which caused hardware queries to fail
even on physical machines with administrator rights. Calling PowerShell
directly has no COM dependency and needs no special PyInstaller hooks.

The resulting HWID is a deterministic SHA-256 hex digest that remains
consistent across reboots but changes if major hardware is replaced.

Compatibility:
    - Windows 10/11
    - Python 3.13+
    - PyInstaller EXE (no extra hidden-import/hook requirements)
"""

from __future__ import annotations

import hashlib
import logging
import subprocess
from typing import Optional

logger = logging.getLogger(__name__)

# Prevents a console window from flashing when this app is built with
# console=False, since subprocess would otherwise try to spawn one.
_CREATE_NO_WINDOW = 0x08000000
_SUBPROCESS_TIMEOUT = 8


# -----------------------------------------------------------------------------
# Custom Exceptions
# -----------------------------------------------------------------------------


class HWIDError(Exception):
    """Base exception for hardware ID generation failures."""


class WMIQueryError(HWIDError):
    """Raised when a hardware query fails or returns no data."""


class HWIDGenerationError(HWIDError):
    """Raised when the HWID cannot be generated from available hardware data."""


# -----------------------------------------------------------------------------
# Query Backends
# -----------------------------------------------------------------------------


def _run_powershell(command: str) -> Optional[str]:
    """Run a PowerShell command and return trimmed stdout, or None on failure."""
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            timeout=_SUBPROCESS_TIMEOUT,
            creationflags=_CREATE_NO_WINDOW,
        )
    except Exception as exc:
        logger.warning("PowerShell query failed to run: %s", exc)
        return None

    if result.returncode != 0:
        logger.warning("PowerShell query returned non-zero exit: %s", result.stderr.strip())
        return None

    output = result.stdout.strip()
    return output or None


def _run_wmic(alias: str, prop: str) -> Optional[str]:
    """Fallback query via the legacy 'wmic' command, for older Windows builds."""
    try:
        result = subprocess.run(
            ["wmic", alias, "get", prop, "/value"],
            capture_output=True,
            text=True,
            timeout=_SUBPROCESS_TIMEOUT,
            creationflags=_CREATE_NO_WINDOW,
        )
    except Exception as exc:
        logger.warning("wmic query failed to run: %s", exc)
        return None

    if result.returncode != 0:
        return None

    for line in result.stdout.splitlines():
        line = line.strip()
        if line.startswith(f"{prop}="):
            return line.split("=", 1)[1].strip() or None

    return None


def _query_property(cim_class: str, prop: str, wmic_alias: str) -> Optional[str]:
    """Query a single WMI property, trying PowerShell CIM first, then wmic."""
    ps_command = (
        f"(Get-CimInstance -ClassName {cim_class} | "
        f"Select-Object -First 1 -ExpandProperty {prop})"
    )
    value = _run_powershell(ps_command)
    if value:
        return value

    logger.warning(
        "Get-CimInstance %s.%s returned nothing, falling back to wmic.",
        cim_class,
        prop,
    )
    return _run_wmic(wmic_alias, prop)


# -----------------------------------------------------------------------------
# Hardware Component Queries
# -----------------------------------------------------------------------------


def _query_bios_serial(wmi_client: object = None) -> Optional[str]:
    """Retrieve the BIOS serial number.

    Returns:
        The BIOS serial string, or None if unavailable.
    """
    try:
        return _query_property("Win32_BIOS", "SerialNumber", "bios")
    except Exception as exc:
        logger.warning("Failed to query BIOS serial: %s", exc)
        return None


def _query_motherboard_serial(wmi_client: object = None) -> Optional[str]:
    """Retrieve the motherboard (baseboard) serial number.

    Returns:
        The motherboard serial string, or None if unavailable.
    """
    try:
        return _query_property("Win32_BaseBoard", "SerialNumber", "baseboard")
    except Exception as exc:
        logger.warning("Failed to query motherboard serial: %s", exc)
        return None


def _query_cpu_id(wmi_client: object = None) -> Optional[str]:
    """Retrieve the CPU Processor ID.

    On multi-socket systems, the ID of the first physical processor
    is used. This provides a stable identifier across reboots.

    Returns:
        The CPU ProcessorId string, or None if unavailable.
    """
    try:
        return _query_property("Win32_Processor", "ProcessorId", "cpu")
    except Exception as exc:
        logger.warning("Failed to query CPU ID: %s", exc)
        return None


# -----------------------------------------------------------------------------
# Normalization
# -----------------------------------------------------------------------------


def _normalize_identifier(raw: Optional[str]) -> str:
    """Normalize a raw hardware identifier string.

    Rules:
        - Strip leading/trailing whitespace.
        - Convert to uppercase for consistency.
        - Replace empty strings, "None", "To Be Filled By O.E.M.",
          "Default String", "Not Available", "System Serial Number",
          and "Base Board Serial Number" with an empty string.

    Args:
        raw: The raw identifier string from WMI.

    Returns:
        A normalized string, or empty string if the value is unusable.
    """
    if raw is None:
        return ""

    cleaned = raw.strip().upper()

    # Known placeholder values returned by BIOS/UEFI on generic hardware
    placeholders = {
        "",
        "NONE",
        "N/A",
        "NA",
        "TO BE FILLED BY O.E.M.",
        "DEFAULT STRING",
        "NOT AVAILABLE",
        "SYSTEM SERIAL NUMBER",
        "BASE BOARD SERIAL NUMBER",
        "NOT SPECIFIED",
        "UNKNOWN",
        "XXXXXXXXXX",
        "0123456789",
        "SERIAL NUMBER",
        "OEM",
    }

    if cleaned in placeholders:
        return ""

    return cleaned


# -----------------------------------------------------------------------------
# HWID Generation
# -----------------------------------------------------------------------------


def _build_hwid(
    bios_serial: Optional[str],
    motherboard_serial: Optional[str],
    cpu_id: Optional[str],
) -> str:
    """Build the final hardware ID from component identifiers.

    The identifiers are concatenated in a fixed order, separated by
    pipe characters, and hashed with SHA-256. This produces a
    64-character hex string that is stable for the same hardware
    configuration.

    If one or more components are missing, the available ones are
    still used. However, if ALL components are missing, an error
    is raised because no reliable fingerprint can be produced.

    Args:
        bios_serial: Normalized BIOS serial number.
        motherboard_serial: Normalized motherboard serial number.
        cpu_id: Normalized CPU processor ID.

    Returns:
        A 64-character SHA-256 hex digest representing the hardware.

    Raises:
        HWIDGenerationError: If no usable hardware identifiers were found.
    """
    bios = _normalize_identifier(bios_serial)
    board = _normalize_identifier(motherboard_serial)
    cpu = _normalize_identifier(cpu_id)

    logger.debug(
        "Normalized identifiers — BIOS: %r, Board: %r, CPU: %r",
        bool(bios),
        bool(board),
        bool(cpu),
    )

    if not bios and not board and not cpu:
        raise HWIDGenerationError(
            "Unable to generate hardware ID. "
            "No valid identifiers were returned by WMI for BIOS, "
            "motherboard, or CPU. This may indicate a virtual machine "
            "or restricted environment."
        )

    # Concatenate in fixed order with deterministic separators.
    # Missing components contribute an empty segment, preserving
    # the structure so that a partial ID is still stable.
    composite = f"BIOS:{bios}|BOARD:{board}|CPU:{cpu}"

    hwid = hashlib.sha256(composite.encode("utf-8")).hexdigest()
    logger.info("Hardware ID generated successfully (%s)", hwid[:16] + "...")
    return hwid


# -----------------------------------------------------------------------------
# Public API
# -----------------------------------------------------------------------------


def get_hwid() -> str:
    """Generate and return the hardware ID of the current machine.

    This is the primary public interface. It queries WMI for BIOS,
    motherboard, and CPU identifiers, normalizes them, and produces
    a deterministic SHA-256 fingerprint.

    Returns:
        A 64-character hexadecimal string representing the hardware.

    Raises:
        HWIDGenerationError: If no usable hardware data is available.
    """
    logger.info("Starting hardware ID generation...")

    bios_serial = _query_bios_serial()
    motherboard_serial = _query_motherboard_serial()
    cpu_id = _query_cpu_id()

    hwid = _build_hwid(bios_serial, motherboard_serial, cpu_id)
    return hwid


def get_hwid_components() -> dict:
    """Return the raw hardware components alongside the generated HWID.

    Useful for diagnostics and support. The raw values are NOT
    the HWID itself; they are the underlying WMI data.

    Returns:
        A dictionary with keys:
            - ``hwid`` (str): The generated SHA-256 fingerprint.
            - ``bios_serial`` (str | None): Raw BIOS serial.
            - ``motherboard_serial`` (str | None): Raw motherboard serial.
            - ``cpu_id`` (str | None): Raw CPU processor ID.

    Raises:
        HWIDGenerationError: If no usable hardware data is available.
    """
    bios_serial = _query_bios_serial()
    motherboard_serial = _query_motherboard_serial()
    cpu_id = _query_cpu_id()

    hwid = _build_hwid(bios_serial, motherboard_serial, cpu_id)

    return {
        "hwid": hwid,
        "bios_serial": bios_serial,
        "motherboard_serial": motherboard_serial,
        "cpu_id": cpu_id,
    }

"""Detection and validation of Cisco Packet Tracer installations."""
import os
import sys
from pathlib import Path
from typing import Optional, List
from app.core.logging import logger
from app.schemas.packet_tracer import PacketTracerInstallationStatus


# Common standard search locations on Windows
COMMON_WINDOWS_PATHS: List[str] = [
    r"D:\cisco packet\Cisco Packet Tracer 9.0.0\bin\PacketTracer.exe",
    r"C:\Program Files\Cisco Packet Tracer 9.0.0\bin\PacketTracer.exe",
    r"C:\Program Files\Cisco Packet Tracer 8.2.2\bin\PacketTracer.exe",
    r"C:\Program Files\Cisco Packet Tracer 8.2.1\bin\PacketTracer.exe",
    r"C:\Program Files\Cisco Packet Tracer 8.2.0\bin\PacketTracer.exe",
    r"C:\Program Files\Cisco Packet Tracer 8.1.1\bin\PacketTracer.exe",
    r"C:\Program Files\Cisco Packet Tracer 8.0.0\bin\PacketTracer.exe",
]


class PacketTracerDetector:
    """Discovers, validates, and inspects Cisco Packet Tracer installations."""

    def __init__(self, preferred_path: Optional[str] = None):
        self.preferred_path = preferred_path

    def detect(self) -> PacketTracerInstallationStatus:
        """Locate and validate Packet Tracer executable.

        Tries the preferred/configured path first, followed by common install locations.
        """
        candidate_paths: List[str] = []
        if self.preferred_path:
            candidate_paths.append(self.preferred_path)

        for p in COMMON_WINDOWS_PATHS:
            if p not in candidate_paths:
                candidate_paths.append(p)

        for path_str in candidate_paths:
            path = Path(path_str)
            if path.is_file():
                return self._inspect_executable(path)

        # Not found at any candidate path
        checked_summary = ", ".join(candidate_paths[:2])
        msg = f"Packet Tracer executable not found. Checked configured path ({checked_summary})."
        logger.warning(f"Packet Tracer detection failed: {msg}")
        return PacketTracerInstallationStatus(
            found=False,
            path=None,
            version=None,
            architecture=None,
            is_valid=False,
            directory=None,
            error_message=msg,
        )

    def _inspect_executable(self, path: Path) -> PacketTracerInstallationStatus:
        """Inspect a located executable for validity, PE architecture, and version."""
        resolved_str = str(path.resolve())
        try:
            # Basic sanity check: file must be accessible and non-empty
            stat = path.stat()
            if stat.st_size < 1024 * 1024:  # Packet Tracer is typically 30MB+
                return PacketTracerInstallationStatus(
                    found=True,
                    path=resolved_str,
                    version=None,
                    architecture=None,
                    is_valid=False,
                    directory=str(path.parent),
                    error_message=f"Executable file is unusually small ({stat.st_size} bytes)",
                )

            # Check PE header
            architecture = self._read_pe_architecture(path)

            # Extract version
            version = self._read_file_version(resolved_str) or "Unknown (Cisco Packet Tracer)"

            logger.info(
                f"Packet Tracer detected: path='{resolved_str}', version='{version}', arch='{architecture}'"
            )

            return PacketTracerInstallationStatus(
                found=True,
                path=resolved_str,
                version=version,
                architecture=architecture or "Windows Executable",
                is_valid=True,
                directory=str(path.parent),
                error_message=None,
            )

        except Exception as e:
            logger.error(f"Failed to inspect Packet Tracer at {resolved_str}: {e}")
            return PacketTracerInstallationStatus(
                found=True,
                path=resolved_str,
                version=None,
                architecture=None,
                is_valid=False,
                directory=str(path.parent),
                error_message=f"Error inspecting file: {str(e)}",
            )

    @staticmethod
    def _read_pe_architecture(path: Path) -> Optional[str]:
        """Read PE header to determine if 64-bit or 32-bit Windows binary."""
        try:
            with open(path, "rb") as f:
                dos_header = f.read(64)
                if len(dos_header) < 64 or dos_header[:2] != b"MZ":
                    return None
                # PE header offset is at offset 0x3C
                pe_offset = int.from_bytes(dos_header[0x3C:0x40], byteorder="little")
                f.seek(pe_offset)
                pe_sig = f.read(4)
                if pe_sig != b"PE\x00\x00":
                    return None
                # Machine type is the next 2 bytes
                machine = int.from_bytes(f.read(2), byteorder="little")
                if machine == 0x8664:
                    return "x64 (64-bit Windows)"
                elif machine == 0x014C:
                    return "x86 (32-bit Windows)"
                elif machine == 0xAA64:
                    return "ARM64 (Windows)"
                return f"PE Machine 0x{machine:04x}"
        except Exception:
            return None

    @staticmethod
    def _read_file_version(filepath: str) -> Optional[str]:
        """Read file version from Windows PE resource using ctypes version.dll."""
        if sys.platform != "win32":
            return None

        try:
            import ctypes
            from ctypes import wintypes

            version_dll = ctypes.windll.version
            size = version_dll.GetFileVersionInfoSizeW(filepath, None)
            if not size:
                return None
            res = ctypes.create_string_buffer(size)
            if not version_dll.GetFileVersionInfoW(filepath, 0, size, res):
                return None

            p_val = ctypes.c_void_p()
            u_len = ctypes.c_uint()
            if not version_dll.VerQueryValueW(res, "\\", ctypes.byref(p_val), ctypes.byref(u_len)):
                return None

            class VS_FIXEDFILEINFO(ctypes.Structure):
                _fields_ = [
                    ("dwSignature", wintypes.DWORD),
                    ("dwStrucVersion", wintypes.DWORD),
                    ("dwFileVersionMS", wintypes.DWORD),
                    ("dwFileVersionLS", wintypes.DWORD),
                    ("dwProductVersionMS", wintypes.DWORD),
                    ("dwProductVersionLS", wintypes.DWORD),
                    ("dwFileFlagsMask", wintypes.DWORD),
                    ("dwFileFlags", wintypes.DWORD),
                    ("dwFileOS", wintypes.DWORD),
                    ("dwFileType", wintypes.DWORD),
                    ("dwFileSubtype", wintypes.DWORD),
                    ("dwFileDateMS", wintypes.DWORD),
                    ("dwFileDateLS", wintypes.DWORD),
                ]

            info = VS_FIXEDFILEINFO.from_address(p_val.value)
            major = (info.dwFileVersionMS >> 16) & 0xFFFF
            minor = info.dwFileVersionMS & 0xFFFF
            build = (info.dwFileVersionLS >> 16) & 0xFFFF
            patch = info.dwFileVersionLS & 0xFFFF
            return f"{major}.{minor}.{build}.{patch}"
        except Exception as ex:
            logger.debug(f"ctypes version extraction failed: {ex}")
            return None


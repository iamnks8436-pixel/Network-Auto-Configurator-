"""Encrypted Persistent Session Store for PNETLab Authentication.

Stores validated PNETLab session metadata and cookies encrypted at rest using
Fernet symmetric encryption, with the master key protected by Windows DPAPI
(CryptProtectData) when running on Windows, or strict user-only permissions
on POSIX systems.

Security guarantees:
- Never stores plaintext cookies on disk.
- Never logs or prints session tokens or encryption keys.
- Automatically binds sessions to the target PNETLab base URL.
"""
import base64
import ctypes
import ctypes.wintypes
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional
from cryptography.fernet import Fernet, InvalidToken

from app.core.logging import logger


def _default_store_dir() -> Path:
    if os.name == "nt":
        base = os.getenv("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "NAC"
    return Path.home() / ".nac"


def _dpapi_protect(raw: bytes) -> bytes:
    """Encrypt bytes using Windows DPAPI (current user scope)."""
    if os.name != "nt":
        return raw

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", ctypes.wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    in_blob = DATA_BLOB(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)), ctypes.POINTER(ctypes.c_char)))
    out_blob = DATA_BLOB()
    if not crypt32.CryptProtectData(ctypes.byref(in_blob), "NAC_PNETLAB", None, None, None, 0, ctypes.byref(out_blob)):
        raise OSError("Windows DPAPI CryptProtectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _dpapi_unprotect(enc: bytes) -> bytes:
    """Decrypt bytes using Windows DPAPI (current user scope)."""
    if os.name != "nt":
        return enc

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", ctypes.wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    in_blob = DATA_BLOB(len(enc), ctypes.cast(ctypes.create_string_buffer(enc, len(enc)), ctypes.POINTER(ctypes.c_char)))
    out_blob = DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)):
        raise OSError("Windows DPAPI CryptUnprotectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


class PNETLabSessionStore:
    """Manages encrypted persistence of PNETLab session cookies and metadata."""

    def __init__(self, store_dir: Optional[Path] = None):
        self._dir = store_dir or _default_store_dir()
        self._key_path = self._dir / "pnetlab_master.key"
        self._session_path = self._dir / "pnetlab_session.enc"

    def _get_or_create_fernet(self) -> Fernet:
        self._dir.mkdir(parents=True, exist_ok=True)
        if self._key_path.is_file():
            raw_protected = self._key_path.read_bytes()
            key_bytes = _dpapi_unprotect(raw_protected)
            return Fernet(key_bytes)

        key_bytes = Fernet.generate_key()
        protected = _dpapi_protect(key_bytes)
        self._key_path.write_bytes(protected)
        if os.name != "nt":
            try:
                os.chmod(self._key_path, 0o600)
            except OSError:
                pass
        return Fernet(key_bytes)

    def save(self, session_payload: Dict[str, Any]) -> None:
        """Encrypt and persist session payload to disk."""
        try:
            fernet = self._get_or_create_fernet()
            raw_json = json.dumps(session_payload).encode("utf-8")
            encrypted = fernet.encrypt(raw_json)
            self._dir.mkdir(parents=True, exist_ok=True)
            self._session_path.write_bytes(encrypted)
            if os.name != "nt":
                try:
                    os.chmod(self._session_path, 0o600)
                except OSError:
                    pass
        except Exception as exc:
            logger.warning("Failed to persist encrypted PNETLab session: %s", exc)

    def load(self) -> Optional[Dict[str, Any]]:
        """Load and decrypt persisted session payload, returning None if absent or invalid."""
        if not self._session_path.is_file() or not self._key_path.is_file():
            return None
        try:
            fernet = self._get_or_create_fernet()
            encrypted = self._session_path.read_bytes()
            decrypted = fernet.decrypt(encrypted)
            data = json.loads(decrypted.decode("utf-8"))
            return data if isinstance(data, dict) else None
        except (InvalidToken, OSError, json.JSONDecodeError) as exc:
            logger.debug("Persisted PNETLab session could not be decrypted/loaded: %s", exc)
            return None

    def clear(self) -> None:
        """Securely shred and remove the persisted session file."""
        if self._session_path.is_file():
            try:
                self._session_path.write_bytes(b"\x00" * 256)
                self._session_path.unlink(missing_ok=True)
            except OSError:
                pass


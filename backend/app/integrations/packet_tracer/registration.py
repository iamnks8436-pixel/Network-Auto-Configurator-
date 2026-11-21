"""Cisco Packet Tracer 9.0.0 External Application (ExApp) Registration Engine.

Generates official .pta (App Meta File) encrypted and signed using Cisco's official
meta.exe utility and PKCS #12 digital certificate bundle.
"""
import os
import subprocess
import datetime
from typing import Optional, Dict, Any
from app.core.logging import logger
from app.core.config import settings
from app.integrations.packet_tracer.detector import PacketTracerDetector

DEFAULT_APP_ID = "net.netacad.cisco.ipctest"
DEFAULT_SECRET = "cisco"


class PacketTracerRegistrationManager:
    """Manages creation, verification, and installation of official Cisco Packet Tracer ExApp metadata."""

    def __init__(self, detector: Optional[PacketTracerDetector] = None):
        self.detector = detector or PacketTracerDetector()

    def get_meta_utility_path(self) -> Optional[str]:
        """Locate Cisco's official meta.exe encryption/signing utility."""
        install = self.detector.detect()
        if not install.found or not install.path:
            return None
        bin_dir = os.path.dirname(install.path)
        meta_exe = os.path.join(bin_dir, "meta.exe")
        if os.path.isfile(meta_exe):
            return meta_exe
        return None

    def get_extensions_dir(self) -> Optional[str]:
        """Locate Packet Tracer's extensions directory."""
        install = self.detector.detect()
        if not install.found or not install.directory:
            return None
        # Parent of bin is Packet Tracer root
        base = install.directory
        if os.path.basename(base).lower() == "bin":
            base = os.path.dirname(base)
        ext_dir = os.path.join(base, "extensions")
        if not os.path.exists(ext_dir):
            try:
                os.makedirs(ext_dir, exist_ok=True)
            except OSError:
                pass
        return ext_dir

    def get_nac_extension_dir(self) -> Optional[str]:
        """Path to extensions/nac directory where NAC .pta is stored."""
        ext_dir = self.get_extensions_dir()
        if not ext_dir:
            return None
        nac_dir = os.path.join(ext_dir, "nac")
        return nac_dir

    def get_registration_status(self) -> Dict[str, Any]:
        """Check whether NAC ExApp is registered and valid in Packet Tracer."""
        meta_tool = self.get_meta_utility_path()
        ext_dir = self.get_extensions_dir()
        nac_dir = self.get_nac_extension_dir()

        pta_path = os.path.join(nac_dir, "nac.pta") if nac_dir else None
        is_registered = bool(pta_path and os.path.isfile(pta_path) and os.path.getsize(pta_path) > 0)
        file_size = os.path.getsize(pta_path) if is_registered else 0

        cert_p12_path = os.path.join(nac_dir, "nac_cert.p12") if nac_dir else None
        has_certificate = bool(cert_p12_path and os.path.isfile(cert_p12_path))

        return {
            "is_registered": is_registered,
            "meta_utility_found": bool(meta_tool),
            "meta_utility_path": meta_tool,
            "extensions_dir": ext_dir,
            "pta_file_path": pta_path if is_registered else None,
            "file_size_bytes": file_size,
            "has_certificate": has_certificate,
            "app_id": DEFAULT_APP_ID,
            "shared_secret": DEFAULT_SECRET,
            "privileges": [
                "GET_NETWORK_INFO",
                "CHANGE_NETWORK_INFO",
                "SIMULATION_MODE",
                "MISC_GUI",
                "FILE",
                "CHANGE_PREFERENCES",
                "CHANGE_GUI",
                "IPC",
                "APPLICATION",
                "MULTIUSER",
            ],
            "loading_mode": "ON_DEMAND",
        }

    def generate_registration(
        self,
        app_id: str = DEFAULT_APP_ID,
        shared_secret: str = DEFAULT_SECRET,
        app_name: str = "Network Auto-Configurator",
        version: str = "1.0",
        pt_version: str = "9.0",
    ) -> Dict[str, Any]:
        """Generate PKCS #12 certificate and use meta.exe to produce official signed .pta package."""
        from cryptography import x509
        from cryptography.x509.oid import NameOID
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives.serialization import pkcs12, BestAvailableEncryption

        meta_exe = self.get_meta_utility_path()
        if not meta_exe:
            raise FileNotFoundError("Cisco meta.exe utility not found in Packet Tracer bin directory")

        nac_dir = self.get_nac_extension_dir()
        if not nac_dir:
            raise FileNotFoundError("Unable to resolve Packet Tracer extensions directory")

        os.makedirs(nac_dir, exist_ok=True)

        # 1. Generate RSA Key & X.509 Certificate
        logger.info("Generating RSA 2048-bit digital certificate for NAC ExApp...")
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

        subject = issuer = x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, app_name),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "NAC Project"),
        ])

        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1))
            .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=365 * 3))
            .sign(key, hashes.SHA256())
        )

        p12_path = os.path.join(nac_dir, "nac_cert.p12")
        p12_password = b"cisco"
        p12_bytes = pkcs12.serialize_key_and_certificates(
            name=b"NAC Publisher",
            key=key,
            cert=cert,
            cas=None,
            encryption_algorithm=BestAvailableEncryption(p12_password),
        )

        with open(p12_path, "wb") as f:
            f.write(p12_bytes)

        # 2. Construct Official Cisco cepMetaDoc XML
        xml_content = f"""<?xml version="1.0" encoding="utf-8"?>
<cepMetaDoc>
  <NAME>{app_name}</NAME>
  <VERSION>{version}</VERSION>
  <PT_VERSION>{pt_version}</PT_VERSION>
  <ID>{app_id}</ID>
  <DESCRIPTION>NAC PTMP IPC Integration Bridge</DESCRIPTION>
  <AUTHOR>NAC Project</AUTHOR>
  <CONTACT>nac@localhost</CONTACT>
  <KEY>{shared_secret}</KEY>
  <LOADING>ON_DEMAND</LOADING>
  <SAVING>ALWAYS</SAVING>
  <INSTANCES>1</INSTANCES>
  <SECURITY_SETTINGS>
    <PRIVILEGE>GET_NETWORK_INFO</PRIVILEGE>
    <PRIVILEGE>CHANGE_NETWORK_INFO</PRIVILEGE>
    <PRIVILEGE>SIMULATION_MODE</PRIVILEGE>
    <PRIVILEGE>MISC_GUI</PRIVILEGE>
    <PRIVILEGE>FILE</PRIVILEGE>
    <PRIVILEGE>CHANGE_PREFERENCES</PRIVILEGE>
    <PRIVILEGE>CHANGE_GUI</PRIVILEGE>
    <PRIVILEGE>IPC</PRIVILEGE>
    <PRIVILEGE>APPLICATION</PRIVILEGE>
    <PRIVILEGE>MULTIUSER</PRIVILEGE>
  </SECURITY_SETTINGS>
</cepMetaDoc>
"""
        xml_path = os.path.join(nac_dir, "nac_app.xml")
        with open(xml_path, "w", encoding="utf-8") as f:
            f.write(xml_content)

        # 3. Invoke Cisco's meta.exe: meta <encrypted-file> <original-file> -c <certificate-file>
        pta_path = os.path.join(nac_dir, "nac.pta")
        logger.info(f"Invoking Cisco meta.exe to sign and encrypt {pta_path}...")

        proc = subprocess.Popen(
            [meta_exe, pta_path, xml_path, "-c", p12_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=nac_dir,
        )
        stdout, stderr = proc.communicate(input="cisco\n", timeout=15)

        if proc.returncode != 0 or not os.path.isfile(pta_path) or os.path.getsize(pta_path) == 0:
            err_msg = f"meta.exe failed with code {proc.returncode}: {stderr or stdout}"
            logger.error(err_msg)
            raise RuntimeError(err_msg)

        logger.info(f"Successfully generated signed Cisco ExApp package at {pta_path} ({os.path.getsize(pta_path)} bytes).")

        return self.get_registration_status()


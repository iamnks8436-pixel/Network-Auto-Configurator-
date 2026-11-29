"""PNETLab Integration Configuration and Settings.

Provides environment-based configuration for connecting to PNETLab (v4.2.10+).
Follows standard NAC settings conventions with strict security guardrails.
"""
import os
from pathlib import Path
from typing import Optional
from pydantic import BaseModel, Field


def _load_env_file() -> None:
    """Load local .env file into os.environ if not already defined.
    
    Checks current working directory, workspace root, and backend root.
    Never exposes secrets in logs.
    """
    candidates = [
        Path.cwd() / ".env",
        Path(__file__).resolve().parents[4] / ".env",
        Path(__file__).resolve().parents[3] / ".env",
        Path(__file__).resolve().parents[2] / ".env",
    ]
    for env_path in candidates:
        if env_path.is_file():
            try:
                with open(env_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            k, v = line.split("=", 1)
                            k = k.strip()
                            v = v.strip().strip("'\"")
                            if k and k not in os.environ:
                                os.environ[k] = v
                break
            except Exception:
                pass


_load_env_file()


class PNETLabSettings(BaseModel):
    """Configuration settings for PNETLab integration."""

    # Target host and connection parameters
    HOST: str = Field(
        default_factory=lambda: os.getenv("PNETLAB_HOST", "192.168.113.128")
    )
    PORT: int = Field(
        default_factory=lambda: int(os.getenv("PNETLAB_PORT", "80"))
    )
    USE_HTTPS: bool = Field(
        default_factory=lambda: os.getenv("PNETLAB_USE_HTTPS", "false").lower() in ("true", "1", "yes")
    )
    BASE_URL: Optional[str] = Field(
        default_factory=lambda: os.getenv("PNETLAB_BASE_URL", None)
    )

    # Timeouts
    CONNECT_TIMEOUT_SEC: float = Field(
        default_factory=lambda: float(os.getenv("PNETLAB_CONNECT_TIMEOUT", "5.0"))
    )
    REQUEST_TIMEOUT_SEC: float = Field(
        default_factory=lambda: float(os.getenv("PNETLAB_REQUEST_TIMEOUT", "10.0"))
    )

    # TLS Verification
    # Security requirement: Enabled by default. Configurable for self-signed development environments.
    VERIFY_TLS: bool = Field(
        default_factory=lambda: os.getenv("PNETLAB_VERIFY_TLS", "true").lower() not in ("false", "0", "no")
    )
    CA_BUNDLE_PATH: Optional[str] = Field(
        default_factory=lambda: os.getenv("PNETLAB_CA_BUNDLE_PATH", None)
    )

    # Authentication credentials (loaded from environment, NEVER hardcoded or defaulted to factory values)
    USERNAME: Optional[str] = Field(
        default_factory=lambda: os.getenv("PNETLAB_USERNAME", None)
    )
    PASSWORD: Optional[str] = Field(
        default_factory=lambda: os.getenv("PNETLAB_PASSWORD", None)
    )
    HTML_CONSOLE_MODE: str = Field(
        default_factory=lambda: os.getenv("PNETLAB_HTML_CONSOLE", "0")  # "0" = native telnet, "1" = HTML5
    )

    # VMware Virtual Machine Guest OS Credentials (separate from web portal credentials)
    # Strictly reserved for out-of-band guest OS diagnostics, service recovery, and VM-level troubleshooting.
    VM_USERNAME: Optional[str] = Field(
        default_factory=lambda: os.getenv("PNETLAB_VM_USERNAME", None)
    )
    VM_PASSWORD: Optional[str] = Field(
        default_factory=lambda: os.getenv("PNETLAB_VM_PASSWORD", None)
    )
    VMX_PATH: Optional[str] = Field(
        default_factory=lambda: os.getenv("PNETLAB_VMX_PATH", r"D:\Pnet\Pnet.vmx")
    )

    # Optional manual session injection (for CAPTCHA environments, temporary & excluded from logs)
    MANUAL_TOKEN_COOKIE: Optional[str] = Field(
        default_factory=lambda: os.getenv("PNETLAB_SESSION_TOKEN", None)
    )
    MANUAL_SESSION_COOKIE: Optional[str] = Field(
        default_factory=lambda: os.getenv("PNETLAB_SESSION_LARAVEL", None)
    )

    @property
    def effective_base_url(self) -> str:
        """Construct or return the effective base URL."""
        if self.BASE_URL:
            return self.BASE_URL.rstrip("/")
        proto = "https" if self.USE_HTTPS else "http"
        return f"{proto}://{self.HOST}:{self.PORT}"


pnetlab_settings = PNETLabSettings()


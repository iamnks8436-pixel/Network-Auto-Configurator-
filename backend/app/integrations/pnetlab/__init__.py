"""PNETLab Integration Package.

Provides client foundation, authentication management, health checks, and models
for integrating PNETLab into the Network Auto-Configurator.
"""
from app.integrations.pnetlab.config import PNETLabSettings, pnetlab_settings
from app.integrations.pnetlab.exceptions import (
    PNETLabError,
    PNETLabConnectionError,
    PNETLabTLSVerificationError,
    PNETLabConfigurationError,
    PNETLabAuthenticationError,
    PNETLabCaptchaRequiredError,
    PNETLabSessionExpiredError,
    PNETLabAPIError,
    PNETLabInvalidResponseError,
)
from app.integrations.pnetlab.models import (
    PNETLabAuthMode,
    PNETLabSessionInfo,
    PNETLabCaptchaHandoff,
    PNETLabHealthStatus,
    PNETLabAPIResponse,
    PNETLabReadinessState,
    PNETLabReadinessReport,
    PNETLabWaitReadinessRequest,
    PNETLabSessionInjectRequest,
    PNETLabCaptchaCompleteRequest,
    PNETLabFolder,
    PNETLabLabSummary,
    PNETLabDiscoveryResult,
    PNETLabLabMetadata,
    PNETLabNodeInfo,
    PNETLabNetworkInfo,
    PNETLabTopologyData,
    PNETLabOpenLabRequest,
    PNETLabTemplateInfo,
    PNETLabLabCreateRequest,
    PNETLabNodeCreateRequest,
    PNETLabP2PLinkRequest,
    PNETLabNodeStatusSummary,
)
from app.integrations.pnetlab.auth import PNETLabAuthManager
from app.integrations.pnetlab.health import PNETLabHealthChecker
from app.integrations.pnetlab.readiness import PNETLabReadinessDetector
from app.integrations.pnetlab.labs import PNETLabLabService
from app.integrations.pnetlab.nodes import PNETLabNodeService
from app.integrations.pnetlab.console import (
    PNETLabConsoleSession,
    PNETLabConsoleManager,
    ConsoleCommandResult,
)
from app.integrations.pnetlab.config_deployer import (
    PNETLabConfigDeployer,
    PNETLabConfigDeployResult,
)
from app.integrations.pnetlab.client import PNETLabClient

__all__ = [
    "PNETLabSettings",
    "pnetlab_settings",
    "PNETLabError",
    "PNETLabConnectionError",
    "PNETLabTLSVerificationError",
    "PNETLabConfigurationError",
    "PNETLabAuthenticationError",
    "PNETLabCaptchaRequiredError",
    "PNETLabSessionExpiredError",
    "PNETLabAPIError",
    "PNETLabInvalidResponseError",
    "PNETLabAuthMode",
    "PNETLabSessionInfo",
    "PNETLabCaptchaHandoff",
    "PNETLabHealthStatus",
    "PNETLabAPIResponse",
    "PNETLabReadinessState",
    "PNETLabReadinessReport",
    "PNETLabWaitReadinessRequest",
    "PNETLabSessionInjectRequest",
    "PNETLabCaptchaCompleteRequest",
    "PNETLabFolder",
    "PNETLabLabSummary",
    "PNETLabDiscoveryResult",
    "PNETLabLabMetadata",
    "PNETLabNodeInfo",
    "PNETLabNetworkInfo",
    "PNETLabTopologyData",
    "PNETLabOpenLabRequest",
    "PNETLabTemplateInfo",
    "PNETLabLabCreateRequest",
    "PNETLabNodeCreateRequest",
    "PNETLabP2PLinkRequest",
    "PNETLabNodeStatusSummary",
    "PNETLabAuthManager",
    "PNETLabHealthChecker",
    "PNETLabReadinessDetector",
    "PNETLabLabService",
    "PNETLabNodeService",
    "PNETLabConsoleSession",
    "PNETLabConsoleManager",
    "ConsoleCommandResult",
    "PNETLabConfigDeployer",
    "PNETLabConfigDeployResult",
    "PNETLabClient",
]


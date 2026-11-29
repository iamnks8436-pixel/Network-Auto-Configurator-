"""Data models and schemas for PNETLab integration."""
from datetime import datetime, timezone
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class PNETLabAuthMode(str, Enum):
    """Authentication mode used by the PNETLab client."""
    AUTOMATED = "automated"
    CAPTCHA_ASSISTED = "captcha_assisted"
    MANUAL_SESSION = "manual_session"
    UNAUTHENTICATED = "unauthenticated"


class PNETLabCaptchaHandoff(BaseModel):
    """Encapsulates handoff instructions for human-assisted CAPTCHA login."""
    login_url: str
    username: Optional[str] = None
    message: str
    status: str = "awaiting_manual_login"
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    instructions: List[str] = Field(default_factory=list)


class PNETLabSessionInfo(BaseModel):
    """Safe session metadata (strictly excludes secret values)."""
    username: Optional[str] = None
    is_authenticated: bool = False
    auth_mode: PNETLabAuthMode = PNETLabAuthMode.UNAUTHENTICATED
    cookies_present: List[str] = Field(default_factory=list)  # Cookie names ONLY
    last_validated_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None


class PNETLabHealthStatus(BaseModel):
    """Structured health check report for PNETLab."""
    is_healthy: bool = False
    host: str
    port: int
    tcp_reachable: bool = False
    http_reachable: bool = False
    https_reachable: bool = False
    api_reachable: bool = False
    authenticated: bool = False
    version: Optional[str] = None
    latency_ms: Optional[float] = None
    details: Dict[str, Any] = Field(default_factory=dict)


class PNETLabAPIResponse(BaseModel):
    """Standardized response from PNETLab / UNetLab API endpoints."""
    code: int = 200
    status: str = "success"
    message: Optional[str] = None
    data: Optional[Any] = None


class PNETLabReadinessState(str, Enum):
    """Discrete operational states during PNETLab VM boot and initialization."""
    VM_UNREACHABLE = "VM unreachable"
    SERVER_STARTING = "server starting"
    SERVER_READY = "server ready"
    CHECKING_SESSION = "checking session"
    SESSION_EXPIRED = "session expired"
    AUTH_REQUIRED = "authentication required"
    AUTHENTICATED = "authenticated"


class PNETLabReadinessReport(BaseModel):
    """Detailed readiness assessment of the PNETLab virtual machine and services."""
    state: PNETLabReadinessState
    is_ready: bool = False
    is_authenticated: bool = False
    host: str
    port: int
    tcp_reachable: bool = False
    http_reachable: bool = False
    http_status_code: Optional[int] = None
    message: str
    latency_ms: Optional[float] = None
    details: Dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PNETLabWaitReadinessRequest(BaseModel):
    """Parameters for polling PNETLab readiness."""
    timeout_sec: float = Field(default=30.0, ge=1.0, le=300.0, description="Max seconds to wait before timing out.")
    poll_interval_sec: float = Field(default=2.0, ge=0.5, le=10.0, description="Interval between health polls in seconds.")


class PNETLabSessionInjectRequest(BaseModel):
    """Request payload for manual session token injection."""
    token: Optional[str] = None
    session: Optional[str] = None
    xsrf_token: Optional[str] = None
    raw_cookie_string: Optional[str] = None


class PNETLabCaptchaCompleteRequest(BaseModel):
    """Request payload to finalize CAPTCHA-assisted login."""
    token: Optional[str] = None
    raw_cookie_string: Optional[str] = None


# ---------------------------------------------------------------------------
# Task 13.3: Lab Discovery & Topology Retrieval Models
# ---------------------------------------------------------------------------

class PNETLabFolder(BaseModel):
    """Represents a directory/folder in PNETLab's lab workspace."""
    name: str
    path: str


class PNETLabLabSummary(BaseModel):
    """Summary metadata for a discovered PNETLab lab."""
    id: Optional[str] = None
    name: str
    path: str
    description: Optional[str] = None
    author: Optional[str] = None
    version: Optional[str] = None
    folder: str = "/"
    node_count: int = 0
    running_nodes: int = 0
    raw: Dict[str, Any] = Field(default_factory=dict)


class PNETLabDiscoveryResult(BaseModel):
    """Result of lab and folder discovery in PNETLab."""
    folders: List[PNETLabFolder] = Field(default_factory=list)
    labs: List[PNETLabLabSummary] = Field(default_factory=list)
    current_folder: str = "/"


class PNETLabLabMetadata(BaseModel):
    """Detailed metadata for an active PNETLab lab session."""
    id: Optional[str] = None
    name: str = "Untitled Lab"
    description: Optional[str] = None
    body: Optional[str] = None
    author: Optional[str] = None
    version: Optional[str] = None
    filename: Optional[str] = None
    path: Optional[str] = None
    raw: Dict[str, Any] = Field(default_factory=dict)


class PNETLabNodeInfo(BaseModel):
    """Runtime node representation retrieved from PNETLab topology."""
    id: str
    name: str
    template: str = "unknown"
    type: str = "qemu"
    image: Optional[str] = None
    cpu: int = 1
    ram: int = 1024
    ethernet: int = 4
    serial: int = 0
    status: int = 0  # 0=stopped, 2=running (UNetLab convention)
    console: Optional[str] = None
    url: Optional[str] = None
    left: float = 0.0
    top: float = 0.0
    icon: Optional[str] = None
    interfaces: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    raw: Dict[str, Any] = Field(default_factory=dict)


class PNETLabNetworkInfo(BaseModel):
    """Runtime network/bridge representation retrieved from PNETLab topology."""
    id: str
    name: str
    type: str = "bridge"
    left: float = 0.0
    top: float = 0.0
    visibility: int = 1
    icon: Optional[str] = None
    raw: Dict[str, Any] = Field(default_factory=dict)


class PNETLabTopologyData(BaseModel):
    """Complete retrieved topology payload from an active PNETLab lab session."""
    metadata: PNETLabLabMetadata
    nodes: Dict[str, PNETLabNodeInfo] = Field(default_factory=dict)
    networks: Dict[str, PNETLabNetworkInfo] = Field(default_factory=dict)
    links: List[Dict[str, Any]] = Field(default_factory=list)
    raw_topology: Dict[str, Any] = Field(default_factory=dict)


class PNETLabOpenLabRequest(BaseModel):
    """Request payload to open/instantiate a PNETLab lab session."""
    path: str = Field(..., description="Full PNETLab lab path, e.g. '/CCNA/Lab1.unl'")


# ---------------------------------------------------------------------------
# Task 13.4: Node Creation, Template Inventory & Lifecycle Models
# ---------------------------------------------------------------------------

class PNETLabTemplateInfo(BaseModel):
    """Represents an available PNETLab node template and its installed images."""
    name: str
    description: Optional[str] = None
    available: bool = True
    images: List[str] = Field(default_factory=list)
    default_type: str = "qemu"
    default_cpu: int = 1
    default_ram: int = 1024
    default_ethernet: int = 4
    device_role: str = "unknown"


class PNETLabLabCreateRequest(BaseModel):
    """Request payload to create a new PNETLab lab."""
    path: str = Field(default="/", description="Folder path where lab will be created")
    name: str = Field(..., min_length=1, description="Lab name without .unl extension")
    version: str = "1"
    author: str = "NAC"
    description: str = ""


class PNETLabNodeCreateRequest(BaseModel):
    """Request payload to create or update a PNETLab node."""
    name: str = Field(..., min_length=1)
    template: str = Field(..., min_length=1)
    type: str = "qemu"
    image: Optional[str] = None
    cpu: int = Field(default=1, ge=1, le=16)
    ram: int = Field(default=1024, ge=64, le=32768)
    ethernet: int = Field(default=4, ge=1, le=32)
    serial: int = Field(default=0, ge=0, le=16)
    left: int = 100
    top: int = 100
    console: str = "telnet"
    icon: Optional[str] = None


class PNETLabP2PLinkRequest(BaseModel):
    """Request payload to create a direct P2P link between two node interfaces."""
    name: str = "P2P"
    src_id: str
    src_if: str
    dest_id: str
    dest_if: str


class PNETLabNodeStatusSummary(BaseModel):
    """Runtime status and console endpoint summary for a PNETLab node."""
    node_id: str
    name: Optional[str] = None
    status: int = 0
    is_running: bool = False
    console_host: str
    console_port: Optional[int] = None
    telnet_url: Optional[str] = None





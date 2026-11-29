"""FastAPI endpoints for PNETLab integration and readiness management."""
from typing import Optional, Dict, Any
import html
import urllib.parse
import httpx
from fastapi import APIRouter, Depends, Form, HTTPException, Query, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.db.database import get_db
from app.models.project import Project
from app.integrations.pnetlab import (
    PNETLabClient,
    PNETLabHealthStatus,
    PNETLabSessionInfo,
    PNETLabCaptchaHandoff,
    PNETLabReadinessReport,
    PNETLabWaitReadinessRequest,
    PNETLabSessionInjectRequest,
    PNETLabCaptchaCompleteRequest,
    PNETLabDiscoveryResult,
    PNETLabLabMetadata,
    PNETLabTopologyData,
    PNETLabOpenLabRequest,
    pnetlab_settings,
)
from app.integrations.pnetlab.exceptions import (
    PNETLabError,
    PNETLabAuthenticationError,
    PNETLabConnectionError,
    PNETLabConfigurationError,
    PNETLabSessionExpiredError,
)
from app.schemas.untm import UNTMTopology

router = APIRouter(prefix="/pnetlab", tags=["PNETLab Integration"])

# Persistent client instance for API operations
_api_pnetlab_client: Optional[PNETLabClient] = None


def get_pnetlab_api_client() -> PNETLabClient:
    """Retrieve or initialize the singleton PNETLabClient for the API layer."""
    global _api_pnetlab_client
    if _api_pnetlab_client is None:
        _api_pnetlab_client = PNETLabClient(pnetlab_settings)
    return _api_pnetlab_client


class PNETLabStatusResponse(BaseModel):
    """Overall status response for PNETLab integration."""
    service: str = "pnetlab-integration"
    host: str
    port: int
    readiness: PNETLabReadinessReport
    health: PNETLabHealthStatus
    session: PNETLabSessionInfo


@router.get("/readiness", response_model=PNETLabReadinessReport)
def get_pnetlab_readiness() -> PNETLabReadinessReport:
    """Assess whether PNETLab VM and web interface are reachable and ready.
    
    States reported:
    - 'VM unreachable'
    - 'server starting'
    - 'server ready'
    - 'authentication required'
    - 'authenticated'
    """
    client = get_pnetlab_api_client()
    return client.check_readiness()


@router.post("/wait-for-readiness", response_model=PNETLabReadinessReport)
def wait_for_pnetlab_readiness(request: PNETLabWaitReadinessRequest) -> PNETLabReadinessReport:
    """Poll PNETLab health until server becomes ready or timeout expires."""
    client = get_pnetlab_api_client()
    return client.wait_for_readiness(
        timeout_sec=request.timeout_sec,
        poll_interval_sec=request.poll_interval_sec,
    )


@router.get("/status", response_model=PNETLabStatusResponse)
def get_pnetlab_status() -> PNETLabStatusResponse:
    """Retrieve comprehensive PNETLab status including readiness, health, and session state."""
    client = get_pnetlab_api_client()
    readiness = client.check_readiness()
    health = client.check_health()
    session = client.session_info
    return PNETLabStatusResponse(
        host=client.settings.HOST,
        port=client.settings.PORT,
        readiness=readiness,
        health=health,
        session=session,
    )


@router.post("/auth/captcha/initiate", response_model=PNETLabCaptchaHandoff)
def initiate_captcha_handoff() -> PNETLabCaptchaHandoff:
    """Initiate human-assisted CAPTCHA authentication handoff."""
    client = get_pnetlab_api_client()
    try:
        return client.initiate_captcha_handoff()
    except PNETLabConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except PNETLabConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except PNETLabError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.post("/auth/captcha/complete", response_model=PNETLabSessionInfo)
def complete_captcha_handoff(request: PNETLabCaptchaCompleteRequest) -> PNETLabSessionInfo:
    """Finalize human-assisted CAPTCHA login with browser session cookies."""
    client = get_pnetlab_api_client()
    try:
        client.complete_captcha_handoff(
            token=request.token,
            raw_cookie_string=request.raw_cookie_string,
        )
        return client.session_info
    except PNETLabAuthenticationError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))
    except PNETLabConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except PNETLabError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/auth/session/inject", response_model=PNETLabSessionInfo)
def inject_pnetlab_session(request: PNETLabSessionInjectRequest) -> PNETLabSessionInfo:
    """Inject existing session cookies with pre-validation via GET /api/auth."""
    client = get_pnetlab_api_client()
    try:
        client.inject_session(
            token=request.token,
            session=request.session,
            xsrf_token=request.xsrf_token,
            raw_cookie_string=request.raw_cookie_string,
        )
        return client.session_info
    except PNETLabAuthenticationError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))
    except PNETLabConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except PNETLabError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/auth/logout")
def logout_pnetlab_session() -> Dict[str, Any]:
    """Terminate the active PNETLab session."""
    client = get_pnetlab_api_client()
    client.logout()
    if _portal_http_client is not None:
        _portal_http_client.cookies.clear()
    return {"status": "logged_out", "message": "PNETLab session terminated."}


_portal_http_client: Optional[httpx.Client] = None


def _get_portal_http(client: PNETLabClient) -> httpx.Client:
    global _portal_http_client
    if _portal_http_client is None:
        _portal_http_client = httpx.Client(
            verify=client.settings.VERIFY_TLS,
            timeout=client.settings.REQUEST_TIMEOUT_SEC,
            follow_redirects=True,
        )
    return _portal_http_client


@router.get("/auth/portal/login", response_class=HTMLResponse)
def pnetlab_login_portal_ui(error: Optional[str] = Query(default=None)) -> HTMLResponse:
    """Render interactive PNETLab login form displaying the live PNETLab CAPTCHA image."""
    client = get_pnetlab_api_client()
    base = client.settings.effective_base_url
    portal_http = _get_portal_http(client)
    portal_http.cookies.clear()

    portal_http.get(f"{base}/store/public/auth/login/offline")
    xsrf = ""
    for c in portal_http.cookies.jar:
        if c.name == "XSRF-TOKEN":
            xsrf = urllib.parse.unquote(c.value)

    cap_resp = portal_http.post(
        f"{base}/captcha",
        json={"id": "login_captcha"},
        headers={"X-XSRF-TOKEN": xsrf, "X-Requested-With": "XMLHttpRequest", "Accept": "application/json"},
    )
    img_html = "<p style='color:#f87171'>Failed to load CAPTCHA</p>"
    try:
        cap_json = cap_resp.json()
        raw_img = (cap_json.get("data") or {}).get("img")
        if isinstance(raw_img, str) and "data:image" in raw_img:
            img_html = raw_img
    except Exception:
        pass

    default_user = html.escape(client.settings.USERNAME or "")
    err_banner = (
        f"<div style='background:#450a0a;border:1px solid #ef4444;color:#fca5a5;padding:8px 12px;border-radius:8px;margin-bottom:12px;font-size:13px'>{html.escape(error)}</div>"
        if error
        else ""
    )

    return HTMLResponse(
        content=f"""<!doctype html>
<html>
<head><title>Sign in to PNETLab</title></head>
<body style="margin:0;background:#0a0a0e;color:#e4e4e7;font-family:system-ui,-apple-system,sans-serif;display:flex;align-items:center;justify-content:center;min-height:100vh">
  <form method="POST" action="/api/pnetlab/auth/portal/submit" style="width:360px;background:#121218;border:1px solid #27272a;border-radius:12px;padding:24px;box-sizing:border-box">
    <h2 style="margin:0 0 6px 0;font-size:18px;color:#fff">Sign in to PNETLab</h2>
    <p style="margin:0 0 16px 0;font-size:12px;color:#a1a1aa">Target: {html.escape(base)} — Session will be encrypted &amp; saved to NAC.</p>
    {err_banner}
    <label style="display:block;font-size:12px;color:#a1a1aa;margin-bottom:4px">Username</label>
    <input name="username" value="{default_user}" required style="width:100%;box-sizing:border-box;padding:8px 10px;margin-bottom:12px;background:#09090b;border:1px solid #27272a;border-radius:6px;color:#fff" />
    <label style="display:block;font-size:12px;color:#a1a1aa;margin-bottom:4px">Password</label>
    <input type="password" name="password" required autofocus style="width:100%;box-sizing:border-box;padding:8px 10px;margin-bottom:12px;background:#09090b;border:1px solid #27272a;border-radius:6px;color:#fff" />
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
      <div style="background:#fff;padding:4px;border-radius:6px;line-height:0">{img_html}</div>
      <a href="/api/pnetlab/auth/portal/login" style="font-size:12px;color:#22d3ee;text-decoration:none">Refresh CAPTCHA</a>
    </div>
    <label style="display:block;font-size:12px;color:#a1a1aa;margin-bottom:4px">CAPTCHA Text</label>
    <input name="captcha" required autocomplete="off" style="width:100%;box-sizing:border-box;padding:8px 10px;margin-bottom:16px;background:#09090b;border:1px solid #27272a;border-radius:6px;color:#fff" />
    <button type="submit" style="width:100%;padding:10px;background:#10b981;color:#fff;border:none;border-radius:8px;font-weight:600;cursor:pointer">Sign In &amp; Save Session</button>
  </form>
</body>
</html>"""
    )


@router.post("/auth/portal/submit", response_class=HTMLResponse)
def pnetlab_login_portal_submit(
    username: str = Form(...),
    password: str = Form(...),
    captcha: str = Form(...),
):
    """Submit user-solved CAPTCHA login to PNETLab and persist encrypted session."""
    client = get_pnetlab_api_client()
    base = client.settings.effective_base_url
    portal_http = _get_portal_http(client)

    xsrf = ""
    for c in portal_http.cookies.jar:
        if c.name == "XSRF-TOKEN":
            xsrf = urllib.parse.unquote(c.value)

    resp = portal_http.post(
        f"{base}/store/public/auth/login/login",
        json={
            "username": username,
            "password": password,
            "html": client.settings.HTML_CONSOLE_MODE,
            "captcha": {"login_captcha": captcha},
        },
        headers={"X-XSRF-TOKEN": xsrf, "X-Requested-With": "XMLHttpRequest", "Accept": "application/json"},
    )
    try:
        body = resp.json()
    except Exception:
        body = {"result": False, "data": f"HTTP {resp.status_code}"}

    if resp.status_code >= 400 or body.get("result") is False:
        err_detail = body.get("data") or body.get("message") or "Login failed"
        if isinstance(err_detail, dict):
            err_detail = err_detail.get("data") or str(err_detail)
        return RedirectResponse(
            url=f"/api/pnetlab/auth/portal/login?error={urllib.parse.quote(str(err_detail))}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    tok = sess = xsrf_new = None
    for c in portal_http.cookies.jar:
        if c.name == "token":
            tok = c.value
        elif c.name == "_session":
            sess = c.value
        elif c.name == "XSRF-TOKEN":
            xsrf_new = c.value

    try:
        client.complete_captcha_handoff(token=tok, session=sess, xsrf_token=xsrf_new)
    except Exception as exc:
        return RedirectResponse(
            url=f"/api/pnetlab/auth/portal/login?error={urllib.parse.quote(str(exc))}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    portal_http.cookies.clear()
    return HTMLResponse(
        content=(
            "<!doctype html><html><body style='background:#0a0a0e;color:#e4e4e7;"
            "font-family:system-ui,sans-serif;display:flex;align-items:center;justify-content:center;height:100vh'>"
            "<div style='text-align:center;padding:24px;border:1px solid #10b981;border-radius:12px;background:#121218'>"
            "<h2 style='color:#34d399;margin-top:0'>PNETLab Authenticated</h2>"
            "<p style='font-size:13px;color:#d4d4d8'>Encrypted session saved to NAC. Closing window...</p>"
            "<script>if(window.opener){window.opener.postMessage('pnetlab-authenticated','*');} setTimeout(()=>window.close(), 1000);</script>"
            "</div></body></html>"
        )
    )


# ---------------------------------------------------------------------------
# Task 13.3: Lab Discovery & Topology Retrieval Endpoints
# ---------------------------------------------------------------------------

def _handle_pnetlab_error(exc: PNETLabError) -> HTTPException:
    if isinstance(exc, (PNETLabAuthenticationError, PNETLabSessionExpiredError)):
        return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))
    if isinstance(exc, PNETLabConnectionError):
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    if isinstance(exc, PNETLabConfigurationError):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.get("/labs", response_model=PNETLabDiscoveryResult)
def list_pnetlab_labs(folder: str = Query(default="/", description="PNETLab folder path")) -> PNETLabDiscoveryResult:
    """Discover existing labs and folders in PNETLab."""
    client = get_pnetlab_api_client()
    try:
        return client.list_labs(folder=folder)
    except PNETLabError as exc:
        raise _handle_pnetlab_error(exc)


@router.post("/labs/open")
def open_pnetlab_lab(request: PNETLabOpenLabRequest) -> Dict[str, Any]:
    """Instantiate/open a PNETLab lab session."""
    client = get_pnetlab_api_client()
    try:
        return client.open_lab(request.path)
    except PNETLabError as exc:
        raise _handle_pnetlab_error(exc)


@router.get("/labs/session/info", response_model=PNETLabLabMetadata)
def get_active_lab_info() -> PNETLabLabMetadata:
    """Retrieve metadata for the currently active PNETLab lab session."""
    client = get_pnetlab_api_client()
    try:
        return client.get_lab_info()
    except PNETLabError as exc:
        raise _handle_pnetlab_error(exc)


@router.get("/labs/session/topology", response_model=PNETLabTopologyData)
def get_active_lab_topology(
    lab_path: Optional[str] = Query(default=None, description="Optional lab path to open before fetching topology"),
) -> PNETLabTopologyData:
    """Retrieve runtime nodes, interfaces, and links from PNETLab."""
    client = get_pnetlab_api_client()
    try:
        return client.get_lab_topology(lab_path=lab_path)
    except PNETLabError as exc:
        raise _handle_pnetlab_error(exc)


@router.get("/labs/session/untm", response_model=UNTMTopology)
def get_active_lab_as_untm(
    lab_path: Optional[str] = Query(default=None, description="Optional lab path to open before converting"),
    project_name: Optional[str] = Query(default=None, description="Optional UNTM topology name"),
) -> UNTMTopology:
    """Retrieve active PNETLab lab topology and convert it to NAC's UNTM format."""
    client = get_pnetlab_api_client()
    try:
        topo_data = client.get_lab_topology(lab_path=lab_path)
        return client.labs.convert_to_untm(topo_data, project_name=project_name)
    except PNETLabError as exc:
        raise _handle_pnetlab_error(exc)


@router.post("/labs/import-to-project/{project_id}", response_model=UNTMTopology)
def import_pnetlab_lab_to_project(
    project_id: str,
    lab_path: Optional[str] = Query(default=None, description="Optional PNETLab lab path to open"),
    db: Session = Depends(get_db),
) -> UNTMTopology:
    """Retrieve a live PNETLab lab topology, convert to UNTM, and persist it into a NAC project."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project {project_id} not found")

    client = get_pnetlab_api_client()
    try:
        topo_data = client.get_lab_topology(lab_path=lab_path)
        untm = client.labs.convert_to_untm(topo_data, project_name=project.name)
        project.topology_data = untm.model_dump(mode="json")
        project.topology_type = "pnetlab"
        db.commit()
        db.refresh(project)
        return untm
    except PNETLabError as exc:
        raise _handle_pnetlab_error(exc)



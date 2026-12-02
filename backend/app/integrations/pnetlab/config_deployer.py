"""PNETLab Configuration Deployment Engine (Task 13.6).

Handles:
- Pre-deployment running-config backups.
- Applying vendor-specific configurations over Telnet console with per-command validation.
- Pre-boot startup config injection via POST /api/labs/session/configs/edit.
- Partial failure detection, bounded retries, and deployment audit history.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.core.logging import logger
from app.integrations.pnetlab.console import ConsoleCommandResult, PNETLabConsoleSession
from app.integrations.pnetlab.exceptions import PNETLabConnectionError


class PNETLabConfigDeployResult(BaseModel):
    """Structured audit record for deploying configuration to a PNETLab node."""
    node_id: str
    device_name: str
    success: bool = False
    backup_config: Optional[str] = None
    commands_total: int = 0
    commands_succeeded: int = 0
    commands_failed: int = 0
    saved: bool = False
    retries_used: int = 0
    errors: List[str] = Field(default_factory=list)
    command_results: List[ConsoleCommandResult] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PNETLabConfigDeployer:
    """Deploys and verifies configurations on PNETLab nodes."""

    def __init__(self, pnetlab_client: Any):
        self._client = pnetlab_client
        self.history: List[PNETLabConfigDeployResult] = []

    def push_startup_config_api(self, node_id: str, config_text: str) -> Dict[str, Any]:
        """Upload startup configuration via POST /api/labs/session/configs/edit."""
        logger.info("Uploading startup config via PNETLab API for node %s...", node_id)
        return self._client.post(
            "/api/labs/session/configs/edit",
            data={"id": str(node_id), "data": config_text},
        )

    def deploy_to_node(
        self,
        node_id: str,
        device_name: str,
        commands: List[str],
        is_vpcs: bool = False,
        is_linux: bool = False,
        backup_before_apply: bool = True,
        save_config: bool = True,
        max_retries: int = 1,
        session: Optional[PNETLabConsoleSession] = None,
    ) -> PNETLabConfigDeployResult:
        """Deploy CLI configuration commands to a running PNETLab node over Telnet console."""
        result = PNETLabConfigDeployResult(
            node_id=str(node_id),
            device_name=device_name,
            commands_total=len(commands),
        )

        active_session = session
        for attempt in range(max_retries + 1):
            try:
                if active_session is None:
                    active_session = self._client.console.get_session(str(node_id), node_name=device_name)

                # 0. Ensure Privileged EXEC (#) mode and disable pagination for Cisco IOS/IOL/vIOS
                is_ios = not is_vpcs and not is_linux
                if is_ios:
                    active_session.send_command("enable")
                    active_session.send_command("terminal length 0")

                # 1. Backup existing running configuration
                if backup_before_apply and is_ios:
                    bkp = active_session.send_command("show running-config")
                    if bkp.success:
                        result.backup_config = bkp.output

                # 2. Enter config mode for Cisco IOS/IOL/vIOS
                apply_cmds = list(commands)
                if is_ios:
                    apply_cmds = [
                        c for c in apply_cmds
                        if c.strip().lower() not in ("configure terminal", "conf t", "end", "write memory", "wr")
                    ]
                    apply_cmds = ["configure terminal"] + apply_cmds + ["end"]

                # 3. Execute and validate each command
                cmd_results = active_session.send_commands(apply_cmds, stop_on_error=False)
                result.command_results = cmd_results

                succeeded = 0
                failed = 0
                errors: List[str] = []
                for cr in cmd_results:
                    if cr.success:
                        succeeded += 1
                    else:
                        failed += 1
                        errors.append(f"[{cr.command}] -> {cr.error_message}")

                result.commands_succeeded = succeeded
                result.commands_failed = failed
                result.errors = errors

                # 4. Save configuration
                if save_config and failed == 0 and not is_linux:
                    save_cmd = "save" if is_vpcs else "write memory"
                    save_res = active_session.send_command(save_cmd)
                    result.saved = save_res.success

                result.success = (failed == 0)
                result.retries_used = attempt
                break

            except PNETLabConnectionError as exc:
                logger.warning("Console connection error on %s (attempt %d): %s", device_name, attempt + 1, exc)
                result.retries_used = attempt
                if attempt < max_retries and active_session is not None:
                    try:
                        active_session.reconnect()
                        continue
                    except Exception:
                        pass
                result.errors.append(str(exc))
                result.success = False
                break

        self.history.append(result)
        return result


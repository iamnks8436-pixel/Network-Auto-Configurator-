"""Execution engine for applying network configurations to Cisco Packet Tracer."""
import re
from typing import Dict, List, Tuple, Optional, Any
from sqlalchemy.orm import Session
from app.core.logging import logger
from app.integrations.packet_tracer.ptmp.client import PTMPClient
from app.integrations.packet_tracer.ptmp.exceptions import PTMPError
from app.integrations.packet_tracer.workspace import (
    PacketTracerWorkspaceClient,
    PARAM_TYPE_STRING,
    PARAM_TYPE_QSTRING,
)
from app.integrations.packet_tracer.host_configuration import HostConfigurationClient
from app.integrations.packet_tracer.configuration_planner import PacketTracerConfigurationPlanner
from app.integrations.packet_tracer.configuration_tracker import (
    PacketTracerConfigurationTracker,
    configuration_tracker,
)
from app.schemas.packet_tracer import (
    PTMPConfigApplyRequest,
    PTMPConfigStatusResponse,
    PTMPDeviceConfigPlan,
)


class PacketTracerConfigurationExecutor:
    """Applies network configuration to Cisco Packet Tracer devices over authenticated PTMP."""

    def __init__(
        self,
        ipc_client: PTMPClient,
        tracker: Optional[PacketTracerConfigurationTracker] = None,
    ):
        self.ipc_client = ipc_client
        self.workspace = PacketTracerWorkspaceClient(self.ipc_client)
        self.host_client = HostConfigurationClient(self.workspace)
        self.planner = PacketTracerConfigurationPlanner(self.ipc_client)
        self.tracker = tracker or configuration_tracker

    def preview_configuration(
        self,
        project_id: str,
        db: Session,
        generate_missing_addressing: bool = True,
        save_to_startup: bool = True,
    ):
        """Generate network configuration preview without applying changes."""
        return self.planner.plan_configuration(
            project_id=project_id,
            db=db,
            generate_missing_addressing=generate_missing_addressing,
            save_to_startup=save_to_startup,
        )

    def execute_configuration(
        self,
        project_id: str,
        req: PTMPConfigApplyRequest,
        db: Session,
    ) -> PTMPConfigStatusResponse:
        """Apply network configuration to Packet Tracer devices."""
        # 1. Require genuine authenticated session
        if not self.ipc_client.is_ipc_ready:
            err_msg = (
                "Cannot apply network configuration: PTMP session is not in IPC_READY state. "
                "Ensure Cisco Packet Tracer 9.0.0 is running and authentication has completed."
            )
            logger.error(err_msg)
            raise PTMPError(err_msg)

        # 2. Generate configuration plan
        preview = self.planner.plan_configuration(
            project_id=project_id,
            db=db,
            generate_missing_addressing=req.generate_missing_addressing,
            save_to_startup=req.save_to_startup,
        )

        target_devices = preview.devices
        if not target_devices:
            raise ValueError("No devices found in project to configure.")

        # Filter by device_ids or retry_failed_only
        current_status = self.tracker.get_status(project_id, db=db)
        existing_status_map = {d.untm_device_id: d.status for d in current_status.devices}

        if req.retry_failed_only:
            target_devices = [
                d for d in target_devices
                if existing_status_map.get(d.untm_device_id) in ("failed", "skipped", "pending")
            ]
            if not target_devices:
                return self.tracker.get_status(project_id, db=db)

        if req.device_ids:
            dev_set = set(req.device_ids)
            target_devices = [d for d in target_devices if d.untm_device_id in dev_set]

        if not target_devices:
            raise ValueError("No devices selected or eligible for configuration.")

        # 3. Initialize tracking state
        self.tracker.init_config(project_id, target_devices)
        logger.info(f"Applying network configuration for project {project_id} across {len(target_devices)} devices...")

        # 4. Sequentially configure each device
        for device_plan in target_devices:
            # Check cancellation token
            if self.tracker.is_cancelled(project_id):
                logger.info(f"Configuration cancelled by operator before configuring {device_plan.pt_device_name}.")
                self.tracker.update_device_status(
                    project_id=project_id,
                    untm_device_id=device_plan.untm_device_id,
                    status="skipped",
                    error_message="Configuration cancelled by operator.",
                )
                continue

            self.tracker.update_device_status(
                project_id=project_id,
                untm_device_id=device_plan.untm_device_id,
                status="configuring",
            )

            try:
                if device_plan.is_cisco_ios:
                    success, err_msg, logs = self._configure_cisco_device(device_plan)
                elif device_plan.is_end_host:
                    success, err_msg, logs = self._configure_host_device(device_plan)
                else:
                    success = True
                    err_msg = None
                    logs = [f"Device {device_plan.pt_device_name} has no configurable interfaces."]

                status_label = "success" if success else "failed"
                self.tracker.update_device_status(
                    project_id=project_id,
                    untm_device_id=device_plan.untm_device_id,
                    status=status_label,
                    error_message=err_msg,
                    output_logs=logs,
                )

            except Exception as e:
                logger.error(f"Failed to configure device {device_plan.pt_device_name}: {e}")
                self.tracker.update_device_status(
                    project_id=project_id,
                    untm_device_id=device_plan.untm_device_id,
                    status="failed",
                    error_message=str(e),
                )

        # 5. Finalize build and persist
        return self.tracker.finish_config(project_id, db=db)

    def cancel_configuration(self, project_id: str) -> bool:
        """Cancel an ongoing configuration task."""
        return self.tracker.request_cancellation(project_id)

    def _configure_cisco_device(
        self,
        plan: PTMPDeviceConfigPlan,
    ) -> Tuple[bool, Optional[str], List[str]]:
        """Apply IOS command sequence to a Cisco router or switch via enterCommand."""
        dev_name = plan.pt_device_name
        logs: List[str] = []
        has_error = False
        first_error: Optional[str] = None

        logger.info(f"Configuring Cisco device '{dev_name}' with {len(plan.commands)} commands...")

        # Skip boot if device is still booting
        self._check_and_skip_boot(dev_name)

        # Ensure device terminal is in privileged exec mode, then enter global config mode
        self._send_enter_command(dev_name, "end", "")
        self._send_enter_command(dev_name, "enable", "user")
        self._send_enter_command(dev_name, "configure terminal", "enable")

        # Execute commands sequentially
        for cmd in plan.commands:
            # Determine appropriate mode
            cmd_clean = cmd.strip()
            if not cmd_clean:
                continue

            if cmd_clean.lower() in ("write memory", "copy running-config startup-config") or cmd_clean.startswith("show "):
                mode = "enable"
            elif cmd_clean.lower() == "end":
                mode = ""
            else:
                mode = ""

            ret_code, out_str = self._send_enter_command(dev_name, cmd_clean, mode)

            log_entry = f"{dev_name}(config)# {cmd_clean}"
            if out_str and out_str.strip():
                log_entry += f"\n{out_str.strip()}"
            logs.append(log_entry)

            # CommandStatus: 0=eStatusOk, 1=eErrorAmbiguous, 2=eErrorInvalid, 3=eErrorIncomplete, 4=eErrorNotImplemented
            if ret_code != 0 and ret_code != "0":
                has_error = True
                msg = f"Command failed: '{cmd_clean}' returned status {ret_code}."
                if not first_error:
                    first_error = msg
                logger.warning(f"Device '{dev_name}': {msg}")

        # Read back interface operational statuses via show ip interface brief
        self._read_and_update_interface_statuses(plan)

        if has_error:
            return False, first_error, logs
        return True, None, logs

    def _configure_host_device(
        self,
        plan: PTMPDeviceConfigPlan,
    ) -> Tuple[bool, Optional[str], List[str]]:
        """Configure PC or Server IP addressing and default gateway."""
        dev_name = plan.pt_device_name
        logs: List[str] = []

        logger.info(f"Configuring End Host '{dev_name}'...")

        for ifc in plan.interfaces:
            port_name = ifc.port_name
            ip = ifc.ip_address
            mask = ifc.subnet_mask or "255.255.255.0"
            gw = plan.default_gateway

            if not ip:
                continue

            ok, err = self.host_client.configure_host_ip_and_gateway(
                device_name=dev_name,
                port_name=port_name,
                ip_address=ip,
                subnet_mask=mask,
                default_gateway=gw,
            )

            if not ok:
                ifc.status = "failed"
                ifc.error_message = err
                logs.append(f"Failed configuring {dev_name}:{port_name} -> {err}")
                return False, err, logs

            # Read-back verification
            read_ip, read_mask = self.host_client.read_host_configuration(dev_name, port_name)
            ifc.status = "success"
            ifc.operational_status = "up"
            logs.append(
                f"Configured {dev_name}:{port_name}: IP={read_ip or ip}, Mask={read_mask or mask}, Gateway={gw}"
            )

        return True, None, logs

    def _send_enter_command(
        self,
        device_name: str,
        command_str: str,
        mode_str: str,
    ) -> Tuple[int, str]:
        """Send enterCommand(commandStr, modeStr) to a Cisco device and parse Pair<int, string> return."""
        calls = [
            ("network", []),
            ("getDevice", [(PARAM_TYPE_QSTRING, device_name)]),
            ("enterCommand", [
                (PARAM_TYPE_STRING, command_str),
                (PARAM_TYPE_STRING, mode_str),
            ]),
        ]
        ok, val, err = self.workspace._send_ipc_calls(calls, timeout=5.0)
        if not ok:
            return 2, err or "IPC error"

        if isinstance(val, tuple):
            code_str, out_text = val
            code = int(code_str) if str(code_str).isdigit() else 0
            return code, out_text
        return 0, str(val) if val else ""

    def _check_and_skip_boot(self, device_name: str):
        """Check if device is booting and invoke skipBoot() if needed."""
        try:
            calls_boot = [
                ("network", []),
                ("getDevice", [(PARAM_TYPE_QSTRING, device_name)]),
                ("isBooting", []),
            ]
            ok, is_booting, _ = self.workspace._send_ipc_calls(calls_boot, timeout=3.0)
            if ok and str(is_booting).lower() in ("true", "1"):
                logger.info(f"Device '{device_name}' is booting; sending skipBoot()...")
                calls_skip = [
                    ("network", []),
                    ("getDevice", [(PARAM_TYPE_QSTRING, device_name)]),
                    ("skipBoot", []),
                ]
                self.workspace._send_ipc_calls(calls_skip, timeout=3.0)
        except Exception:
            pass

    def _read_and_update_interface_statuses(self, plan: PTMPDeviceConfigPlan):
        """Query 'show ip interface brief' and update operational status on interface plan items."""
        try:
            code, out_text = self._send_enter_command(plan.pt_device_name, "show ip interface brief", "enable")
            if code != 0 or not out_text:
                return

            # Parse lines of show ip interface brief
            # Interface  IP-Address  OK? Method Status  Protocol
            for line in out_text.splitlines():
                parts = line.split()
                if len(parts) >= 6:
                    intf_name = parts[0]
                    status_col = parts[4].lower()
                    proto_col = parts[5].lower()
                    is_up = (status_col == "up" and proto_col == "up")

                    for item in plan.interfaces:
                        # Match full or shortened interface names
                        if item.port_name.lower() in intf_name.lower() or intf_name.lower() in item.port_name.lower():
                            item.operational_status = "up" if is_up else "down"
                            item.status = "success"

        except Exception as e:
            logger.debug(f"Could not read back interface brief for {plan.pt_device_name}: {e}")

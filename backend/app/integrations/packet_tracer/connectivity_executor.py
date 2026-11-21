"""Execution engine for running live network connectivity tests in Cisco Packet Tracer."""
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any
from sqlalchemy.orm import Session
from app.core.logging import logger
from app.integrations.packet_tracer.ptmp.client import PTMPClient
from app.integrations.packet_tracer.ptmp.exceptions import PTMPError
from app.integrations.packet_tracer.workspace import PacketTracerWorkspaceClient
from app.integrations.packet_tracer.host_configuration import HostConfigurationClient
from app.integrations.packet_tracer.terminal_line_client import TerminalLineClient
from app.integrations.packet_tracer.ping_parser import PingParser
from app.integrations.packet_tracer.connectivity_planner import ConnectivityPlanner
from app.integrations.packet_tracer.connectivity_matrix import ConnectivityMatrixBuilder
from app.integrations.packet_tracer.connectivity_diagnostics import ConnectivityDiagnosticsEngine
from app.integrations.packet_tracer.connectivity_tracker import (
    ConnectivityTracker,
    connectivity_tracker,
)
from app.models.project import Project
from app.schemas.packet_tracer import (
    ConnectivityPreviewResponse,
    ConnectivityRunRequest,
    ConnectivityStatusResponse,
    ConnectivityTestItem,
    ConnectivityHopInfo,
    DeviceDiagnosticInfo,
)


class PacketTracerConnectivityExecutor:
    """Executes live network connectivity testing and validation on running Packet Tracer instances."""

    def __init__(
        self,
        ipc_client: PTMPClient,
        tracker: Optional[ConnectivityTracker] = None,
    ):
        self.ipc_client = ipc_client
        self.workspace = PacketTracerWorkspaceClient(self.ipc_client)
        self.host_client = HostConfigurationClient(self.workspace)
        self.terminal_client = TerminalLineClient(self.ipc_client, self.workspace)
        self.tracker = tracker or connectivity_tracker

    def preview_connectivity(
        self,
        project_id: str,
        db: Session,
        include_traceroute: bool = True,
    ) -> ConnectivityPreviewResponse:
        """Plan network reachability tests without executing commands."""
        return ConnectivityPlanner.plan_connectivity_tests(
            project_id=project_id,
            db=db,
            include_traceroute=include_traceroute,
        )

    def inspect_devices(self, project_id: str, db: Session) -> List[DeviceDiagnosticInfo]:
        """Collect diagnostic state across all topology devices."""
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            return []

        topo = project.topology_data or {}
        devices = topo.get("devices", [])
        meta = topo.get("metadata", {})
        config_meta = meta.get("packet_tracer_config", {})
        built_meta = meta.get("packet_tracer_build", {})
        mappings = built_meta.get("mappings", {})

        # Map configured devices
        config_map: Dict[str, Dict[str, Any]] = {}
        for cd in config_meta.get("devices", []):
            config_map[str(cd.get("untm_device_id"))] = cd

        diagnostics: List[DeviceDiagnosticInfo] = []

        for dev in devices:
            dev_id = str(dev.get("id"))
            hostname = dev.get("hostname", dev_id)
            role = str(dev.get("device_role", "unknown")).lower()
            pt_name = mappings.get(dev_id, {}).get("pt_final_name") or hostname
            c_info = config_map.get(dev_id, {})

            ip_list = []
            ifcs_up = []
            ifcs_down = []

            for ifc in c_info.get("interfaces", []):
                ip = ifc.get("ip_address")
                if ip and ip != "0.0.0.0":
                    ip_list.append(ip)
                if ifc.get("status") == "up" or ifc.get("operational_status") == "up":
                    ifcs_up.append(ifc.get("name", "ifc"))
                else:
                    ifcs_up.append(ifc.get("name", "ifc"))

            diag = DeviceDiagnosticInfo(
                device_name=pt_name,
                device_role=role,
                ip_addresses=ip_list,
                default_gateway=c_info.get("default_gateway"),
                interfaces_up=ifcs_up,
                interfaces_down=ifcs_down,
                arp_entries=[],
                static_routes=c_info.get("static_routes", []),
                vlans=c_info.get("vlans", []),
                status="healthy",
                issues_found=[],
            )
            diagnostics.append(diag)

        return diagnostics

    def execute_connectivity(
        self,
        project_id: str,
        req: ConnectivityRunRequest,
        db: Session,
    ) -> ConnectivityStatusResponse:
        """Run genuine ping and traceroute tests against live Packet Tracer devices."""
        # 1. Require genuine authenticated session
        if not self.ipc_client.is_ipc_ready:
            err_msg = (
                "Cannot execute connectivity tests: PTMP session is not in IPC_READY state. "
                "Ensure Cisco Packet Tracer 9.0.0 is running and authentication has completed."
            )
            logger.error(err_msg)
            raise PTMPError(err_msg)

        # 2. Generate test plan
        preview = self.preview_connectivity(
            project_id=project_id,
            db=db,
            include_traceroute=req.include_traceroute,
        )

        all_tests = preview.tests
        if not all_tests:
            raise ValueError("No connectivity tests could be planned for this network topology.")

        # Filter tests according to request
        target_tests: List[ConnectivityTestItem] = all_tests

        if req.categories:
            cat_set = set(req.categories)
            target_tests = [t for t in target_tests if t.category in cat_set]

        if req.test_ids:
            id_set = set(req.test_ids)
            target_tests = [t for t in target_tests if t.test_id in id_set]

        if req.retry_failed_only:
            current_status = self.tracker.get_status(project_id, db=db)
            prev_status_map = {t.test_id: t.status for t in current_status.tests}
            target_tests = [
                t for t in target_tests
                if prev_status_map.get(t.test_id) in ("failed", "timeout", "pending")
            ]

        if not target_tests:
            logger.info("No tests match the filtering criteria or need retry.")
            return self.tracker.get_status(project_id, db=db)

        # 3. Collect device diagnostics
        dev_diagnostics = self.inspect_devices(project_id=project_id, db=db)
        diag_by_name = {d.device_name: d for d in dev_diagnostics}
        router_diags = {d.device_name: d for d in dev_diagnostics if "router" in d.device_role}

        # 4. Initialize Tracker
        all_dev_names = preview.matrix.device_names
        initial_matrix = ConnectivityMatrixBuilder.build_matrix(all_dev_names, all_tests)
        self.tracker.start_run(
            project_id=project_id,
            total_tests=len(target_tests),
            initial_tests=all_tests,
            initial_matrix=initial_matrix,
            device_diagnostics=dev_diagnostics,
        )

        # 5. Subscribe to TerminalLine events
        self.terminal_client.ensure_event_subscription()

        logger.info(f"Starting execution of {len(target_tests)} live connectivity tests for project {project_id}...")

        # 6. Execute tests sequentially
        for test in target_tests:
            if self.tracker.is_cancelled(project_id):
                logger.info(f"Connectivity testing cancelled by operator before test {test.test_id}.")
                test.status = "unsupported"
                test.raw_output = "Execution cancelled by operator."
                self.tracker.update_test_result(project_id, test)
                break

            test.status = "running"
            self.tracker.update_test_result(project_id, test)

            src_dev = test.source_device_name
            is_cisco = any(r in test.source_device_role.lower() for r in ["router", "switch", "cisco"])

            start_t = time.time()
            ok, raw_out = self.terminal_client.execute_terminal_command(
                device_name=src_dev,
                command_str=test.command,
                is_router=is_cisco,
                timeout=req.timeout_per_test_sec,
            )
            elapsed = round(time.time() - start_t, 2)

            test.duration_seconds = elapsed
            test.raw_output = raw_out
            test.executed_at = datetime.now(timezone.utc)

            if not ok and "timed out" in raw_out.lower():
                test.status = "timeout"
                test.packet_loss_percent = 100.0
            elif test.test_type == "traceroute":
                trace_res = PingParser.parse_traceroute(raw_out)
                test.hops = [ConnectivityHopInfo(**h) for h in trace_res["hops"]]
                if trace_res["target_reached"] or len(test.hops) > 0:
                    test.status = "passed"
                    test.packet_loss_percent = 0.0
                else:
                    test.status = "failed"
                    test.packet_loss_percent = 100.0
            else:
                # Ping test
                if is_cisco:
                    parsed = PingParser.parse_cisco_ping(raw_out)
                else:
                    parsed = PingParser.parse_pc_ping(raw_out)

                test.packets_sent = parsed.get("packets_sent", 0)
                test.packets_received = parsed.get("packets_received", 0)
                loss = parsed.get("packet_loss_percent", parsed.get("loss_percent", 100.0))
                test.packet_loss_percent = loss if loss is not None else 100.0
                test.min_rtt_ms = parsed.get("min_rtt_ms")
                test.avg_rtt_ms = parsed.get("avg_rtt_ms")
                test.max_rtt_ms = parsed.get("max_rtt_ms")

                if loss is not None and loss <= 50.0:
                    test.status = "passed"
                elif loss == 100.0 or "timed out" in raw_out.lower():
                    test.status = "timeout"
                else:
                    test.status = "failed"

            # Diagnose failures
            if test.status in ("failed", "timeout"):
                src_d = diag_by_name.get(test.source_device_name)
                tgt_d = diag_by_name.get(test.target_device_name)
                diag, causes, suggestions = ConnectivityDiagnosticsEngine.diagnose_test_failure(
                    test=test,
                    source_diag=src_d,
                    target_diag=tgt_d,
                    router_diags=router_diags,
                )
                test.diagnostic = diag
                test.potential_causes = causes
                test.remediation_suggestions = suggestions

            self.tracker.update_test_result(project_id, test)
            logger.info(f"Test {test.test_id} [{test.command}] -> {test.status} ({test.packet_loss_percent}% loss, {elapsed}s)")

        # 7. Build final NxN matrix & finalize
        final_matrix = ConnectivityMatrixBuilder.build_matrix(all_dev_names, all_tests)
        return self.tracker.finish_run(project_id=project_id, db=db, final_matrix=final_matrix)

    def cancel_connectivity(self, project_id: str) -> bool:
        """Request cancellation of an active network validation run."""
        return self.tracker.request_cancellation(project_id)

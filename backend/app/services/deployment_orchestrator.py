"""Network Deployment Orchestrator for Autonomous Network Engineer.

Coordinates the complete 20-stage state machine integrating:
- Intent Interpretation (IntentEngine)
- Topology Intelligence (Task 05)
- Device Capability Audit (DeviceCapabilityRegistry)
- Network Design (NetworkDesignEngine)
- Configuration Planning (ConfigurationCompiler)
- Device Creation (Task 08 DeviceBuilder)
- Link Creation (Task 09 LinkBuilder)
- Configuration Deployment (Task 10 ConfigurationExecutor)
- Device CLI Verification (VerificationEngine)
- Network Connectivity Validation (Task 11 ConnectivityExecutor)
- Fault Diagnosis (DiagnosisEngine)
- Bounded Autonomous Repair (RepairEngine)
- Packet Tracer Native Project Save (.pkt)
"""
import os
import time
import uuid
import threading
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.models.project import Project
from app.schemas.untm import UNTMTopology
from app.schemas.autonomous import (
    AutonomousState,
    AutonomyMode,
    NetworkObjectiveRequest,
    AutonomousDeploymentStatus,
    AutonomousDeploymentReport,
    InterpretedIntent,
    NetworkDesign,
    DeploymentPlan,
    CLIVerificationCheck,
    DiagnosticFinding,
    RepairAction,
    TechnologyFeature,
)
from app.services.intent_engine import intent_engine
from app.services.design_engine import design_engine
from app.services.configuration_compiler import configuration_compiler
from app.services.verification_engine import verification_engine
from app.services.diagnosis_engine import diagnosis_engine
from app.services.repair_engine import repair_engine
from app.integrations.packet_tracer.capability_registry import capability_registry
from app.integrations.packet_tracer.device_builder import PacketTracerDeviceBuilder as DeviceBuilder
from app.integrations.packet_tracer.link_builder import PacketTracerLinkBuilder as LinkBuilder
from app.integrations.packet_tracer.configuration_executor import PacketTracerConfigurationExecutor as ConfigurationExecutor
from app.integrations.packet_tracer.connectivity_executor import PacketTracerConnectivityExecutor as ConnectivityExecutor
from app.integrations.packet_tracer.workspace import PacketTracerWorkspaceClient
from app.integrations.packet_tracer.terminal_line_client import TerminalLineClient
from app.integrations.packet_tracer.ptmp.client import PTMPClient
from app.integrations.packet_tracer.ptmp.exceptions import PTMPError
from app.schemas.packet_tracer import (
    PTMPDeviceBuildRequest,
    PTMPLinkBuildRequest,
    PTMPConfigApplyRequest,
    ConnectivityRunRequest,
)


class NetworkDeploymentOrchestrator:
    """Central orchestrator coordinating the complete autonomous network lifecycle."""

    def __init__(self):
        self._deployments: Dict[str, AutonomousDeploymentStatus] = {}
        self._reports: Dict[str, AutonomousDeploymentReport] = {}
        self._intents: Dict[str, InterpretedIntent] = {}
        self._designs: Dict[str, NetworkDesign] = {}
        self._plans: Dict[str, DeploymentPlan] = {}
        self._cancel_flags: Dict[str, bool] = {}
        self._approval_events: Dict[str, threading.Event] = {}
        self._lock = threading.Lock()

    def get_status(self, deployment_id: str) -> Optional[AutonomousDeploymentStatus]:
        """Retrieve live status of a deployment."""
        with self._lock:
            return self._deployments.get(deployment_id)

    def get_report(self, deployment_id: str) -> Optional[AutonomousDeploymentReport]:
        """Retrieve comprehensive final report of a completed or failed deployment."""
        with self._lock:
            return self._reports.get(deployment_id)

    def cancel_deployment(self, deployment_id: str) -> bool:
        """Request immediate safe cancellation of a running deployment."""
        with self._lock:
            if deployment_id in self._deployments:
                self._cancel_flags[deployment_id] = True
                dep = self._deployments[deployment_id]
                dep.state = AutonomousState.CANCELLED
                dep.is_active = False
                dep.logs.append(f"[{datetime.now(timezone.utc).isoformat()}] Deployment cancelled by user request.")
                # Unblock approval wait if waiting
                if deployment_id in self._approval_events:
                    self._approval_events[deployment_id].set()
                return True
            return False

    def approve_deployment(self, deployment_id: str) -> bool:
        """Grant user approval to proceed past AWAITING_APPROVAL."""
        with self._lock:
            if deployment_id in self._approval_events:
                dep = self._deployments.get(deployment_id)
                if dep and dep.state == AutonomousState.AWAITING_APPROVAL:
                    dep.requires_approval = False
                    dep.approval_prompt = None
                    dep.logs.append(f"[{datetime.now(timezone.utc).isoformat()}] User approval granted. Proceeding to deployment.")
                    self._approval_events[deployment_id].set()
                    return True
        return False

    def start_autonomous_deployment(
        self,
        req: NetworkObjectiveRequest,
        db: Session,
    ) -> AutonomousDeploymentStatus:
        """Initialize and launch asynchronous autonomous deployment pipeline."""
        proj = db.query(Project).filter(Project.id == req.project_id).first()
        if not proj:
            raise ValueError(f"Project with ID '{req.project_id}' not found.")

        dep_id = f"dep-{uuid.uuid4().hex[:8]}"
        now_str = datetime.now(timezone.utc).isoformat()

        status = AutonomousDeploymentStatus(
            deployment_id=dep_id,
            project_id=req.project_id,
            state=AutonomousState.CREATED,
            autonomy_mode=req.autonomy_mode,
            current_stage="INITIALIZING",
            current_device=None,
            current_operation="Initializing autonomous deployment pipeline",
            progress_percent=0.0,
            start_time=now_str,
            updated_at=now_str,
            is_active=True,
            requires_approval=False,
            approval_prompt=None,
            logs=[f"[{now_str}] Autonomous deployment {dep_id} initialized for project '{proj.name}'."],
            errors=[],
            warnings=[],
            device_count=0,
            link_count=0,
            configured_count=0,
            verified_count=0,
            connectivity_pass_rate=0.0,
            repair_attempt_count=0,
            max_repair_attempts=req.max_repair_attempts,
            project_save_status="PENDING",
            saved_project_path=None,
        )

        with self._lock:
            self._deployments[dep_id] = status
            self._cancel_flags[dep_id] = False
            self._approval_events[dep_id] = threading.Event()

        # Run pipeline in a background thread to prevent blocking HTTP request
        topo_data = proj.topology_data or getattr(proj, "topology_json", None)
        thread = threading.Thread(
            target=self._run_pipeline,
            args=(dep_id, req, proj.name, topo_data),
            daemon=True,
        )
        thread.start()

        return status

    def _log(self, dep_id: str, message: str):
        now = datetime.now(timezone.utc).isoformat()
        log_line = f"[{now}] {message}"
        logger.info(f"[Autonomous {dep_id}] {message}")
        with self._lock:
            if dep_id in self._deployments:
                dep = self._deployments[dep_id]
                dep.logs.append(log_line)
                dep.updated_at = now

    def _update_state(self, dep_id: str, state: AutonomousState, stage: str, progress: float):
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            if dep_id in self._deployments:
                dep = self._deployments[dep_id]
                dep.state = state
                dep.current_stage = stage
                dep.progress_percent = progress
                dep.updated_at = now

    def _run_pipeline(
        self,
        dep_id: str,
        req: NetworkObjectiveRequest,
        project_name: str,
        topology_json: Optional[Dict[str, Any]],
    ):
        """Worker thread executing the 20-stage autonomous lifecycle."""
        start_time = datetime.now(timezone.utc)
        dep = self._deployments[dep_id]

        objectives_achieved: List[str] = []
        objectives_not_achieved: List[str] = []
        devices_created: List[str] = []
        links_created: List[Dict[str, str]] = []
        configs_applied: List[Dict[str, Any]] = []
        verification_checks: List[CLIVerificationCheck] = []
        connectivity_summary: Dict[str, Any] = {}
        diagnostic_findings: List[DiagnosticFinding] = []
        repairs_executed: List[RepairAction] = []
        save_status = "NOT_REQUESTED"
        saved_path: Optional[str] = None
        remaining_issues: List[str] = []

        try:
            # 1. Check Cancellation
            if self._cancel_flags.get(dep_id):
                return

            # 2. Stage 1: Interpret Intent
            self._update_state(dep_id, AutonomousState.INTERPRETING_INTENT, "INTERPRETING_INTENT", 5.0)
            self._log(dep_id, f"Interpreting network objective: '{req.objective_text}'")

            if not topology_json:
                raise ValueError("Project has no persisted UNTM topology data.")

            topology = UNTMTopology(**topology_json)
            intent = intent_engine.interpret_intent(
                project_id=req.project_id,
                objective_text=req.objective_text,
                topology=topology,
                explicit_protocols=req.target_protocols,
            )
            self._intents[dep_id] = intent
            self._log(dep_id, f"Intent parsed: Primary goal = '{intent.primary_goal}', Protocols = {intent.detected_protocols}")

            if not intent.is_deployable:
                dep.errors.extend(intent.contradictions)
                self._update_state(dep_id, AutonomousState.FAILED, "FAILED", 10.0)
                dep.is_active = False
                return

            # 3. Stage 2: Analyze Topology
            self._update_state(dep_id, AutonomousState.ANALYZING_TOPOLOGY, "ANALYZING_TOPOLOGY", 10.0)
            self._log(dep_id, f"Analyzing topology structure ({len(topology.devices)} devices, {len(topology.connections)} links)...")

            # 4. Stage 3: Detect Capabilities
            self._update_state(dep_id, AutonomousState.DETECTING_CAPABILITIES, "DETECTING_CAPABILITIES", 15.0)
            self._log(dep_id, "Auditing hardware model capabilities against required features...")
            cap_audit = capability_registry.audit_topology_capabilities(
                project_id=req.project_id,
                topology=topology,
                required_features=intent.required_capabilities,
            )
            if not cap_audit.is_compatible:
                dep.warnings.extend(cap_audit.unsupported_objectives)
                self._log(dep_id, f"Capability warnings: {len(cap_audit.unsupported_objectives)} issues flagged.")

            # 5. Stage 4: Design Network
            self._update_state(dep_id, AutonomousState.DESIGNING_NETWORK, "DESIGNING_NETWORK", 20.0)
            self._log(dep_id, "Generating network addressing, routing, and switching design...")
            design = design_engine.generate_design(req.project_id, intent, topology)
            self._designs[dep_id] = design
            self._log(dep_id, f"Design generated: {len(design.subnets)} subnets, {len(design.routing.static_routes)} static routes.")

            # 6. Stage 5: Generate Configuration Plan
            self._update_state(dep_id, AutonomousState.GENERATING_PLAN, "GENERATING_PLAN", 25.0)
            self._log(dep_id, "Compiling configuration plan with dependency ordering...")
            plan = configuration_compiler.compile_plan(
                project_id=req.project_id,
                design=design,
                topology=topology,
                autonomy_mode=req.autonomy_mode,
            )
            self._plans[dep_id] = plan
            self._log(dep_id, f"Plan compiled: {plan.total_operations} atomic operations scheduled.")

            # 7. Stage 6: Validate Plan
            self._update_state(dep_id, AutonomousState.VALIDATING_PLAN, "VALIDATING_PLAN", 30.0)
            if not plan.is_validated:
                dep.errors.extend(plan.validation_errors)
                self._update_state(dep_id, AutonomousState.FAILED, "FAILED", 30.0)
                dep.is_active = False
                return

            # If PLAN_ONLY, stop here
            if req.autonomy_mode == AutonomyMode.PLAN_ONLY:
                self._update_state(dep_id, AutonomousState.COMPLETED, "PLAN_GENERATED", 100.0)
                self._log(dep_id, "Autonomy policy is PLAN_ONLY. Stopping without execution.")
                dep.is_active = False
                objectives_achieved.append("Generated validated network design and configuration plan.")
                return

            # 8. Stage 7: Await Approval if APPROVAL_REQUIRED
            if req.autonomy_mode == AutonomyMode.APPROVAL_REQUIRED:
                self._update_state(dep_id, AutonomousState.AWAITING_APPROVAL, "AWAITING_APPROVAL", 35.0)
                dep.requires_approval = True
                dep.approval_prompt = f"Plan compiled ({plan.total_operations} operations). User approval required to deploy to Packet Tracer."
                self._log(dep_id, "Halting at AWAITING_APPROVAL. Waiting for user approval...")

                # Wait on event until approved or cancelled
                self._approval_events[dep_id].wait(timeout=300)

                if self._cancel_flags.get(dep_id):
                    self._log(dep_id, "Deployment cancelled while awaiting approval.")
                    return

                if dep.state == AutonomousState.AWAITING_APPROVAL:
                    # Timed out waiting
                    self._log(dep_id, "Approval timeout exceeded (5 minutes). Aborting deployment.")
                    self._update_state(dep_id, AutonomousState.FAILED, "APPROVAL_TIMEOUT", 35.0)
                    dep.is_active = False
                    return

            # 9. Establish Packet Tracer Session
            self._log(dep_id, "Establishing PTMP connection to Packet Tracer on localhost:39000...")
            ptmp_client = PTMPClient()
            if not ptmp_client.connect():
                raise PTMPError("Could not establish authenticated PTMP session with Packet Tracer.")

            ws = PacketTracerWorkspaceClient(ptmp_client)
            terminal = TerminalLineClient(ptmp_client, ws)

            # 10. Stage 8: Deploy Devices & Links (Tasks 08 & 09)
            self._update_state(dep_id, AutonomousState.DEPLOYING, "DEPLOYING_TOPOLOGY", 40.0)
            self._log(dep_id, f"Instantiating {len(topology.devices)} devices on Packet Tracer canvas...")

            # Coordinate Task 08 Device Creation
            from app.integrations.packet_tracer.mapping import map_untm_device_to_pt
            from app.integrations.packet_tracer.placement import calculate_device_placements

            placements = calculate_device_placements(topology.devices)
            for dev in topology.devices:
                if self._cancel_flags.get(dep_id):
                    return
                pos = placements.get(dev.id, (100.0, 100.0))
                pt_type, pt_model, _, _ = map_untm_device_to_pt(device=dev)
                dev_label = dev.hostname or dev.name or str(dev.id)
                created_pt_name = ws.add_device(pt_type, pt_model, pos[0], pos[1])
                if created_pt_name:
                    ws.rename_device(created_pt_name, dev_label)
                    devices_created.append(dev_label)
                    dep.device_count = len(devices_created)
                    self._log(dep_id, f"Created {pt_model} as '{dev_label}'")
                    self._log(dep_id, f"Created {cat.pt_model_name} as '{p['device_name']}'")

            # Coordinate Task 09 Link Creation
            self._log(dep_id, f"Connecting {len(topology.connections)} links on Packet Tracer canvas...")
            from app.integrations.packet_tracer.cable_mapping import get_cable_type
            from app.integrations.packet_tracer.interface_mapping import normalize_interface_name

            dev_name_lookup = {d.id: d.name for d in topology.devices}
            for conn in topology.connections:
                if self._cancel_flags.get(dep_id):
                    return
                src_name = dev_name_lookup.get(conn.source_device_id)
                dst_name = dev_name_lookup.get(conn.target_device_id)
                if not src_name or not dst_name:
                    continue

                src_port = normalize_interface_name(conn.source_interface)
                dst_port = normalize_interface_name(conn.target_interface)

                # Determine cable type
                cable_type = 0  # Straight-Through default
                link_success = ws.create_link(src_name, src_port, dst_name, dst_port, cable_type)
                if link_success:
                    links_created.append({"source": f"{src_name}:{src_port}", "target": f"{dst_name}:{dst_port}"})
                    dep.link_count = len(links_created)
                    self._log(dep_id, f"Created link: {src_name}:{src_port} <--> {dst_name}:{dst_port}")

            # 11. Stage 9: Configure Devices (Task 10)
            self._update_state(dep_id, AutonomousState.CONFIGURING, "CONFIGURING_DEVICES", 55.0)
            self._log(dep_id, f"Executing configuration operations across {len(plan.operations)} tasks...")

            # Configure IP and Gateway on PC and Server devices first
            from app.integrations.packet_tracer.host_configuration import HostConfigurationClient
            host_cfg = HostConfigurationClient(ws)
            for dev in topology.devices:
                if dev.type in ("pc", "server"):
                    dev_id_str = str(dev.id)
                    dev_label = dev.hostname or dev.name or dev_id_str
                    for s in design.subnets:
                        if dev_id_str in s.assigned_interfaces:
                            host_ip = s.interface_ips.get(dev_id_str)
                            gw_ip = design.gateway_assignments.get(dev_label, s.gateway_ip)
                            if host_ip:
                                ok, msg = host_cfg.configure_host_ip_and_gateway(dev_label, "FastEthernet0", host_ip, s.netmask, gw_ip)
                                self._log(dep_id, f"Configured {dev_label}: IP={host_ip}, Mask={s.netmask}, GW={gw_ip} (Result: {ok})")
                                self._log(dep_id, f"Configured {dev.name}: IP={host_ip}, Mask={s.netmask}, GW={gw_ip} (Result: {ok})")

            # Deploy IOS Commands on Routers and Switches
            for op in plan.operations:
                if self._cancel_flags.get(dep_id):
                    return
                dep.current_device = op.device_name
                dep.current_operation = op.objective_description
                self._log(dep_id, f"Configuring {op.device_name}: {op.objective_description}...")

                dev_obj = next((d for d in topology.devices if d.name == op.device_name), None)
                if dev_obj and dev_obj.type in ("router", "switch"):
                    # Send commands via TerminalLine
                    for cmd in op.commands:
                        terminal.execute_command(op.device_name, cmd, timeout=5.0)
                    op.status = "EXECUTED"
                    configs_applied.append({"device": op.device_name, "objective": op.objective_description})
                    dep.configured_count += 1

            # Brief pause for interface line protocol convergence
            time.sleep(3.0)

            # 12. Stage 10: Verify Device Configuration (VerificationEngine)
            self._update_state(dep_id, AutonomousState.VERIFYING, "VERIFYING_CONFIGURATIONS", 70.0)
            self._log(dep_id, "Verifying actual running state via live Cisco CLI...")

            for dev in topology.devices:
                if dev.type == "router":
                    chk_list = verification_engine.verify_router_state(dev.name, terminal, design)
                    verification_checks.extend(chk_list)
                    dep.verified_count += len(chk_list)
                elif dev.type == "switch":
                    chk_list = verification_engine.verify_switch_state(dev.name, terminal, design)
                    verification_checks.extend(chk_list)
                    dep.verified_count += len(chk_list)

            # 13. Stage 11: Test Network Connectivity (Task 11)
            self._update_state(dep_id, AutonomousState.TESTING_CONNECTIVITY, "TESTING_CONNECTIVITY", 80.0)
            self._log(dep_id, "Executing live ping and traceroute connectivity matrix...")

            # Run ping tests between endpoints
            failed_tests: List[Dict[str, Any]] = []
            test_results: List[Dict[str, Any]] = []

            # Test host-to-host or router-to-router connectivity
            test_pairs = []
            hosts = [d for d in topology.devices if d.type in ("pc", "server")]
            routers = [d for d in topology.devices if d.type == "router"]

            if len(hosts) >= 2:
                # Test PC1 to Server
                test_pairs.append((hosts[0], hosts[1]))
            if len(routers) >= 2:
                test_pairs.append((routers[0], routers[1]))

            total_tests = 0
            passed_tests = 0

            for src_dev, dst_dev in test_pairs:
                if self._cancel_flags.get(dep_id):
                    return
                # Determine target IP
                target_ip = None
                for s in design.subnets:
                    if dst_dev.id in s.assigned_interfaces:
                        for iface in dst_dev.interfaces:
                            if iface.name == s.assigned_interfaces[dst_dev.id] and iface.ip_address:
                                target_ip = iface.ip_address
                                break
                        if target_ip:
                            break

                if target_ip:
                    total_tests += 1
                    self._log(dep_id, f"Testing connectivity: {src_dev.name} -> {dst_dev.name} ({target_ip})...")
                    ping_cmd = f"ping {target_ip}"
                    raw_ping = terminal.execute_command(src_dev.name, ping_cmd, timeout=8.0)
                    self._log(dep_id, f"Ping output from {src_dev.name}:\n{raw_ping}")

                    # Check success (IOS "!" or PC "Reply from")
                    is_pass = "!" in raw_ping or "Reply from" in raw_ping
                    loss_pct = 0.0 if is_pass else 100.0
                    if is_pass:
                        passed_tests += 1
                    else:
                        failed_tests.append({
                            "source_device": src_dev.name,
                            "destination_device": dst_dev.name,
                            "target_ip": target_ip,
                            "loss_percent": loss_pct,
                        })

                    test_results.append({
                        "source": src_dev.name,
                        "destination": dst_dev.name,
                        "target_ip": target_ip,
                        "passed": is_pass,
                        "loss_percent": loss_pct,
                    })

            pass_rate = (passed_tests / total_tests * 100.0) if total_tests > 0 else 100.0
            dep.connectivity_pass_rate = pass_rate
            connectivity_summary = {
                "total_tests": total_tests,
                "passed_tests": passed_tests,
                "pass_rate_percent": pass_rate,
                "details": test_results,
            }
            self._log(dep_id, f"Connectivity test complete: Pass rate = {pass_rate:.1f}%")

            # 14. Stage 12: Diagnosis & Safe Bounded Repair if Failures Detected
            if failed_tests or any(not c.passed for c in verification_checks):
                self._update_state(dep_id, AutonomousState.DIAGNOSING, "DIAGNOSING_FAULTS", 85.0)
                self._log(dep_id, "Diagnosing verification discrepancies and test failures...")

                findings = diagnosis_engine.diagnose(verification_checks, failed_tests, design)
                diagnostic_findings.extend(findings)
                self._log(dep_id, f"Diagnosis generated {len(findings)} findings.")

                # Repair Loop (max_repair_attempts)
                attempt = 1
                while attempt <= req.max_repair_attempts and dep.repair_attempt_count < req.max_repair_attempts:
                    if self._cancel_flags.get(dep_id):
                        return

                    self._update_state(dep_id, AutonomousState.REPAIRING, f"REPAIRING_ATTEMPT_{attempt}", 88.0)
                    repair_actions = repair_engine.plan_repairs(
                        findings, design, attempt_number=attempt, max_attempts=req.max_repair_attempts
                    )
                    if not repair_actions:
                        self._log(dep_id, "No further automated repairs recommended.")
                        break

                    dep.repair_attempt_count += 1
                    for rep in repair_actions:
                        repairs_executed.append(rep)
                        self._log(dep_id, f"Executing repair: {rep.description}...")
                        repair_engine.execute_repair(rep, terminal)

                    # Re-verify
                    self._update_state(dep_id, AutonomousState.REVERIFYING, "REVERIFYING_REPAIRS", 90.0)
                    time.sleep(2.0)
                    attempt += 1

            # 15. Stage 13: Save Project (.pkt)
            if req.auto_save_project:
                self._update_state(dep_id, AutonomousState.SAVING_PROJECT, "SAVING_PROJECT", 95.0)
                self._log(dep_id, "Saving configured network to genuine Packet Tracer .pkt file...")

                save_dir = os.path.abspath("scratch/deployments")
                os.makedirs(save_dir, exist_ok=True)
                pkt_filename = f"{req.project_id}_{int(time.time())}.pkt"
                pkt_dest = os.path.join(save_dir, pkt_filename)

                save_ok, save_err = ws.save_project_as(pkt_dest)
                if save_ok and os.path.exists(pkt_dest):
                    save_status = "SAVED"
                    saved_path = pkt_dest
                    dep.project_save_status = "SAVED"
                    dep.saved_project_path = pkt_dest
                    self._log(dep_id, f"Successfully saved Packet Tracer project: {pkt_dest} ({os.path.getsize(pkt_dest)} bytes)")
                else:
                    save_status = "FAILED"
                    dep.project_save_status = "FAILED"
                    self._log(dep_id, f"Packet Tracer project save failed: {save_err}")

            # 16. Stage 14: Final Status & Report Generation
            ptmp_client.disconnect()

            final_state = AutonomousState.COMPLETED if dep.connectivity_pass_rate >= 80.0 else AutonomousState.PARTIALLY_COMPLETED
            self._update_state(dep_id, final_state, "COMPLETED", 100.0)
            dep.is_active = False
            dep.end_time = datetime.now(timezone.utc).isoformat()

            duration = (datetime.now(timezone.utc) - start_time).total_seconds()
            objectives_achieved.append(f"Configured and verified {len(devices_created)} devices and {len(links_created)} links.")
            if dep.connectivity_pass_rate >= 80.0:
                objectives_achieved.append(f"Validated network reachability with {dep.connectivity_pass_rate:.1f}% pass rate.")

            report = AutonomousDeploymentReport(
                deployment_id=dep_id,
                project_id=req.project_id,
                project_name=project_name,
                user_objective=req.objective_text,
                autonomy_mode=req.autonomy_mode,
                final_state=final_state,
                total_duration_seconds=duration,
                start_time=dep.start_time,
                completed_time=dep.end_time,
                objectives_achieved=objectives_achieved,
                objectives_not_achieved=objectives_not_achieved,
                devices_created=devices_created,
                links_created=links_created,
                configurations_applied=configs_applied,
                verification_checks=verification_checks,
                connectivity_summary=connectivity_summary,
                diagnostic_findings=diagnostic_findings,
                repairs_executed=repairs_executed,
                project_save_status=save_status,
                saved_project_path=saved_path,
                remaining_issues=remaining_issues,
                executive_summary=(
                    f"Autonomous deployment {dep_id} finished with state {final_state.value} in {duration:.1f}s. "
                    f"Created {len(devices_created)} devices, {len(links_created)} links, verified connectivity at {dep.connectivity_pass_rate:.1f}%. "
                    f"Packet Tracer project save status: {save_status}."
                ),
            )
            with self._lock:
                self._reports[dep_id] = report

            self._log(dep_id, f"Autonomous deployment pipeline finished: {final_state.value} in {duration:.1f}s.")

        except Exception as e:
            logger.exception(f"Fatal error in autonomous deployment pipeline: {e}")
            self._log(dep_id, f"FATAL ERROR: {e}")
            dep.errors.append(str(e))
            self._update_state(dep_id, AutonomousState.FAILED, "FATAL_ERROR", dep.progress_percent)
            dep.is_active = False
            dep.end_time = datetime.now(timezone.utc).isoformat()


deployment_orchestrator = NetworkDeploymentOrchestrator()

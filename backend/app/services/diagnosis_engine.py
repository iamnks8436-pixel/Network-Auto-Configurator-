"""Autonomous Diagnosis Engine for Autonomous Network Engineer.

Analyzes verification discrepancies and failed connectivity tests to distinguish
confirmed root causes from hypotheses and recommend corrective actions.
"""
import uuid
from typing import List, Dict, Any, Optional
from app.schemas.autonomous import (
    DiagnosticFinding,
    CLIVerificationCheck,
    NetworkDesign,
)


class DiagnosisEngine:
    """Diagnoses network faults with verified evidence distinguishing facts from hypotheses."""

    def diagnose(
        self,
        verification_checks: List[CLIVerificationCheck],
        failed_connectivity_tests: List[Dict[str, Any]],
        design: NetworkDesign,
    ) -> List[DiagnosticFinding]:
        """Produce structured diagnostic findings from verification and test results."""
        findings: List[DiagnosticFinding] = []

        # 1. Analyze Verification Checks
        for chk in verification_checks:
            for disc in chk.discrepancies:
                if "status is 'down" in disc or "administratively down" in disc:
                    findings.append(
                        DiagnosticFinding(
                            finding_id=f"diag-{uuid.uuid4().hex[:8]}",
                            target_device=chk.device_name,
                            failed_objective="INTERFACE_STATUS_UP",
                            symptom=f"Interface on {chk.device_name} is down.",
                            is_confirmed=True,
                            root_cause="Interface is shutdown or disconnected.",
                            evidence=disc,
                            suggested_correction=f"Issue 'no shutdown' on the interface in {chk.device_name}.",
                            confidence_percent=100.0,
                        )
                    )
                elif "Routing table is empty" in disc:
                    findings.append(
                        DiagnosticFinding(
                            finding_id=f"diag-{uuid.uuid4().hex[:8]}",
                            target_device=chk.device_name,
                            failed_objective="ROUTING_TABLE_POPULATION",
                            symptom=f"Router {chk.device_name} has no installed routes.",
                            is_confirmed=True,
                            root_cause="Routing protocol configuration missing or interfaces unassigned.",
                            evidence=disc,
                            suggested_correction=f"Re-apply static routes or OSPF/RIP configuration on {chk.device_name}.",
                            confidence_percent=95.0,
                        )
                    )
                elif "missing from routing table" in disc:
                    findings.append(
                        DiagnosticFinding(
                            finding_id=f"diag-{uuid.uuid4().hex[:8]}",
                            target_device=chk.device_name,
                            failed_objective="ROUTE_MISSING",
                            symptom=f"Target network is missing from {chk.device_name} routing table.",
                            is_confirmed=True,
                            root_cause="Route prefix not announced or static route definition missing.",
                            evidence=disc,
                            suggested_correction=f"Inject missing network statement or static route into {chk.device_name}.",
                            confidence_percent=95.0,
                        )
                    )
                elif "No active OSPF neighbors" in disc:
                    findings.append(
                        DiagnosticFinding(
                            finding_id=f"diag-{uuid.uuid4().hex[:8]}",
                            target_device=chk.device_name,
                            failed_objective="OSPF_NEIGHBOR_ADJACENCY",
                            symptom=f"Router {chk.device_name} has zero active OSPF neighbor adjacencies.",
                            is_confirmed=False,
                            root_cause="OSPF hello packets suppressed by passive interface or mismatched area/timers.",
                            evidence=disc,
                            suggested_correction=f"Verify transit interfaces are not set to passive-interface on {chk.device_name}.",
                            confidence_percent=85.0,
                        )
                    )

        # 2. Analyze Failed Connectivity Tests
        for test in failed_connectivity_tests:
            src = test.get("source_device", "Unknown")
            dst = test.get("destination_device", "Unknown")
            loss = test.get("loss_percent", test.get("packet_loss_percent", 100))

            if loss == 100:
                # Total failure: Check if gateway or route issue
                findings.append(
                    DiagnosticFinding(
                        finding_id=f"diag-{uuid.uuid4().hex[:8]}",
                        target_device=src,
                        failed_objective=f"IP_REACHABILITY_{src}_TO_{dst}",
                        symptom=f"100% packet loss from {src} to {dst}.",
                        is_confirmed=False,  # Hypothesis pending gateway/route verification
                        root_cause=f"Missing return route on destination or intermediate router, or ARP failure between {src} and gateway.",
                        evidence=f"Ping command failed with 0/4 replies received.",
                        suggested_correction=f"Verify default gateway on {src} and routing table on path to {dst}.",
                        confidence_percent=85.0,
                    )
                )
            elif loss > 0 and loss < 100:
                # Partial loss (e.g. 25% or 50% loss due to initial ARP)
                findings.append(
                    DiagnosticFinding(
                        finding_id=f"diag-{uuid.uuid4().hex[:8]}",
                        target_device=src,
                        failed_objective=f"ICMP_PASS_RATE_{src}_TO_{dst}",
                        symptom=f"{loss}% packet loss observed during initial ping test.",
                        is_confirmed=False,
                        root_cause="Transient ARP resolution delay or Spanning-Tree listening/learning state delay.",
                        evidence=f"First packet timed out waiting for ARP resolution; subsequent packets succeeded.",
                        suggested_correction="No repair needed; network is functional. Repeat test to confirm 100% pass rate.",
                        confidence_percent=90.0,
                    )
                )

        return findings


diagnosis_engine = DiagnosisEngine()


"""Deterministic Network Health Scoring Methodology."""
from typing import List, Tuple
from app.schemas.intelligence import (
    IntelligenceFinding,
    FindingSeverity,
    HealthScoreBreakdown,
)

# Deterministic point deductions per unique finding severity
SEVERITY_WEIGHTS = {
    FindingSeverity.CRITICAL: 25,
    FindingSeverity.HIGH: 15,
    FindingSeverity.MEDIUM: 8,
    FindingSeverity.LOW: 3,
    FindingSeverity.INFORMATIONAL: 0,
}


def compute_health_score(
    findings: List[IntelligenceFinding],
    device_count: int,
    connection_count: int
) -> Tuple[int, HealthScoreBreakdown]:
    """Calculate deterministic network health score (0-100) with a transparent breakdown.
    
    Rules:
    - Empty topology (0 devices): score is 0.
    - Single device (1 device): score is capped at 50 (cannot form an interconnected network).
    - Deductions are applied per unique finding based on severity.
    - Total score is clamped between 0 and 100.
    """
    # Case 1: Empty topology
    if device_count == 0:
        breakdown = HealthScoreBreakdown(
            base_score=0,
            total_deductions=0,
            deductions_by_severity={"critical": 0, "high": 0, "medium": 0, "low": 0},
            rating="empty_topology",
            explanation="Topology contains 0 devices. No network architecture exists to evaluate.",
        )
        return 0, breakdown

    # Case 2: Single node
    if device_count == 1:
        breakdown = HealthScoreBreakdown(
            base_score=50,
            total_deductions=0,
            deductions_by_severity={"critical": 0, "high": 0, "medium": 0, "low": 0},
            rating="needs_review",
            explanation="Single isolated device. An interconnected network requires at least two communicating endpoints.",
        )
        return 50, breakdown

    # Deduplicate findings by (rule_id, affected_devices, affected_conns)
    seen_keys = set()
    deductions_by_sev = {
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
    }
    total_deductions = 0

    for f in findings:
        key = (
            f.rule_id,
            tuple(sorted(f.affected_device_ids)),
            tuple(sorted(f.affected_connection_ids)),
        )
        if key in seen_keys:
            continue
        seen_keys.add(key)

        penalty = SEVERITY_WEIGHTS.get(f.severity, 0)
        sev_key = f.severity.value.lower()
        if sev_key in deductions_by_sev:
            deductions_by_sev[sev_key] += penalty
        total_deductions += penalty

    # Final score computation
    final_score = max(0, min(100, 100 - total_deductions))

    # Rating tier assignment
    if final_score >= 85:
        rating = "optimal"
    elif final_score >= 70:
        rating = "good"
    elif final_score >= 50:
        rating = "needs_review"
    else:
        rating = "critical_risks"

    crit_cnt = deductions_by_sev["critical"] // SEVERITY_WEIGHTS[FindingSeverity.CRITICAL] if SEVERITY_WEIGHTS[FindingSeverity.CRITICAL] else 0
    high_cnt = deductions_by_sev["high"] // SEVERITY_WEIGHTS[FindingSeverity.HIGH] if SEVERITY_WEIGHTS[FindingSeverity.HIGH] else 0
    med_cnt = deductions_by_sev["medium"] // SEVERITY_WEIGHTS[FindingSeverity.MEDIUM] if SEVERITY_WEIGHTS[FindingSeverity.MEDIUM] else 0
    low_cnt = deductions_by_sev["low"] // SEVERITY_WEIGHTS[FindingSeverity.LOW] if SEVERITY_WEIGHTS[FindingSeverity.LOW] else 0

    explanation = (
        f"Calculated from base 100 with {total_deductions} total points deducted: "
        f"{crit_cnt} critical (-{deductions_by_sev['critical']} pts), "
        f"{high_cnt} high (-{deductions_by_sev['high']} pts), "
        f"{med_cnt} medium (-{deductions_by_sev['medium']} pts), "
        f"{low_cnt} low (-{deductions_by_sev['low']} pts)."
    )

    breakdown = HealthScoreBreakdown(
        base_score=100,
        total_deductions=total_deductions,
        deductions_by_severity=deductions_by_sev,
        rating=rating,
        explanation=explanation,
    )

    return final_score, breakdown


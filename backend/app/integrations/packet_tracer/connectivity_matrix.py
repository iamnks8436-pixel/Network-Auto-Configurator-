"""Connectivity matrix generator for visual NxN device communication status."""
from typing import List, Dict, Tuple, Optional
from app.schemas.packet_tracer import (
    ConnectivityMatrix,
    ConnectivityMatrixCell,
    ConnectivityTestItem,
)


class ConnectivityMatrixBuilder:
    """Constructs and updates NxN device-to-device reachability matrices."""

    @staticmethod
    def build_matrix(device_names: List[str], test_items: List[ConnectivityTestItem]) -> ConnectivityMatrix:
        """Compute the matrix from a collection of executed or planned connectivity tests."""
        # Index results by (source_device_name, target_device_name)
        result_map: Dict[Tuple[str, str], ConnectivityTestItem] = {}
        for t in test_items:
            result_map[(t.source_device_name, t.target_device_name)] = t

        cells: List[ConnectivityMatrixCell] = []
        pass_count = 0
        total_eval = 0

        for s in device_names:
            for t in device_names:
                if s == t:
                    # Self-connectivity is always passing
                    cells.append(
                        ConnectivityMatrixCell(
                            source_device=s,
                            target_device=t,
                            status="pass",
                            loss_percent=0.0,
                            rtt_avg_ms=0.0,
                        )
                    )
                    pass_count += 1
                    total_eval += 1
                    continue

                test = result_map.get((s, t))
                if test:
                    total_eval += 1
                    cell_status = "not_tested"
                    if test.status == "passed":
                        cell_status = "pass"
                        pass_count += 1
                    elif test.status == "failed":
                        cell_status = "fail"
                    elif test.status == "timeout":
                        cell_status = "timeout"
                    elif test.status == "unsupported":
                        cell_status = "unsupported"

                    cells.append(
                        ConnectivityMatrixCell(
                            source_device=s,
                            target_device=t,
                            status=cell_status,
                            loss_percent=test.packet_loss_percent,
                            rtt_avg_ms=test.avg_rtt_ms,
                        )
                    )
                else:
                    cells.append(
                        ConnectivityMatrixCell(
                            source_device=s,
                            target_device=t,
                            status="not_tested",
                        )
                    )

        pass_rate = round((pass_count / total_eval) * 100.0, 1) if total_eval > 0 else 0.0

        return ConnectivityMatrix(
            device_names=device_names,
            cells=cells,
            pass_rate_percent=pass_rate,
        )


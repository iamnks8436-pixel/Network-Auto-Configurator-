"""Thread-safe lifecycle tracking and persistence for Packet Tracer network connectivity testing."""
import threading
import uuid
from datetime import datetime, timezone
from typing import Dict, Optional, List, Any
from sqlalchemy.orm import Session
from app.core.logging import logger
from app.models.project import Project
from app.schemas.packet_tracer import (
    ConnectivityStatusResponse,
    ConnectivityTestItem,
    ConnectivityMatrix,
    DeviceDiagnosticInfo,
)


class ConnectivityTracker:
    """Thread-safe state manager for live network validation runs."""

    def __init__(self):
        self._lock = threading.Lock()
        self._active_runs: Dict[str, Dict[str, Any]] = {}
        self._cancellation_flags: Dict[str, bool] = {}

    def start_run(
        self,
        project_id: str,
        total_tests: int,
        initial_tests: List[ConnectivityTestItem],
        initial_matrix: ConnectivityMatrix,
        device_diagnostics: List[DeviceDiagnosticInfo],
    ) -> str:
        """Initialize an active validation execution session."""
        with self._lock:
            run_id = str(uuid.uuid4())
            self._cancellation_flags[project_id] = False
            self._active_runs[project_id] = {
                "project_id": project_id,
                "run_id": run_id,
                "status": "running",
                "total_tests": total_tests,
                "passed_count": 0,
                "failed_count": 0,
                "timeout_count": 0,
                "unsupported_count": 0,
                "pass_rate_percent": 0.0,
                "tests": initial_tests,
                "matrix": initial_matrix,
                "device_diagnostics": device_diagnostics,
                "started_at": datetime.now(timezone.utc),
                "completed_at": None,
                "duration_seconds": 0.0,
                "message": f"Executing {total_tests} network validation tests...",
            }
            return run_id

    def update_test_result(self, project_id: str, test_item: ConnectivityTestItem):
        """Update individual test result in-memory and refresh counters."""
        with self._lock:
            run = self._active_runs.get(project_id)
            if not run:
                return

            tests = run["tests"]
            for idx, t in enumerate(tests):
                if t.test_id == test_item.test_id:
                    tests[idx] = test_item
                    break

            # Recalculate counters
            passed = sum(1 for t in tests if t.status == "passed")
            failed = sum(1 for t in tests if t.status == "failed")
            timeouts = sum(1 for t in tests if t.status == "timeout")
            unsupported = sum(1 for t in tests if t.status == "unsupported")
            evaluated = passed + failed + timeouts + unsupported

            run["passed_count"] = passed
            run["failed_count"] = failed
            run["timeout_count"] = timeouts
            run["unsupported_count"] = unsupported
            run["pass_rate_percent"] = round((passed / evaluated) * 100.0, 1) if evaluated > 0 else 0.0

    def is_cancelled(self, project_id: str) -> bool:
        """Check if cancellation was requested for this project's active run."""
        with self._lock:
            return self._cancellation_flags.get(project_id, False)

    def request_cancellation(self, project_id: str) -> bool:
        """Signal cancellation for an active connectivity test run."""
        with self._lock:
            if project_id in self._active_runs:
                self._cancellation_flags[project_id] = True
                self._active_runs[project_id]["status"] = "cancelled"
                self._active_runs[project_id]["message"] = "Network testing cancelled by user."
                return True
            return False

    def finish_run(
        self,
        project_id: str,
        db: Session,
        final_matrix: ConnectivityMatrix,
    ) -> ConnectivityStatusResponse:
        """Finalize test run and persist structured results to database."""
        with self._lock:
            run = self._active_runs.get(project_id)
            if not run:
                return self.get_status(project_id, db=db)

            now = datetime.now(timezone.utc)
            start = run["started_at"]
            duration = (now - start).total_seconds() if start else 0.0

            run["completed_at"] = now
            run["duration_seconds"] = duration
            run["matrix"] = final_matrix

            passed = run["passed_count"]
            failed = run["failed_count"]
            timeouts = run["timeout_count"]
            total = run["total_tests"]

            if run["status"] == "cancelled":
                status = "cancelled"
                msg = f"Testing cancelled: {passed}/{total} passed."
            elif passed == total and total > 0:
                status = "completed"
                msg = f"All {total} network connectivity tests PASSED! Network is fully operational."
            elif passed > 0 and (failed > 0 or timeouts > 0):
                status = "partial"
                msg = f"Testing completed with warnings: {passed}/{total} passed, {failed} failed, {timeouts} timed out."
            else:
                status = "failed"
                msg = f"Network testing failed: 0/{total} tests passed."

            run["status"] = status
            run["message"] = msg

            # Persist to UNTM topology metadata
            self._persist_to_db(project_id, run, db)

            return ConnectivityStatusResponse(**run)

    def get_status(self, project_id: str, db: Optional[Session] = None) -> ConnectivityStatusResponse:
        """Retrieve active in-memory run or restore from database metadata."""
        with self._lock:
            if project_id in self._active_runs:
                return ConnectivityStatusResponse(**self._active_runs[project_id])

        # If not active in memory, query from DB
        if db:
            project = db.query(Project).filter(Project.id == project_id).first()
            if project:
                topo = project.topology_data or {}
                meta = topo.get("metadata", {})
                conn_meta = meta.get("packet_tracer_connectivity")
                if conn_meta:
                    return ConnectivityStatusResponse(
                        project_id=project_id,
                        run_id=conn_meta.get("run_id", "persisted"),
                        status=conn_meta.get("status", "completed"),
                        total_tests=conn_meta.get("total_tests", 0),
                        passed_count=conn_meta.get("passed_count", 0),
                        failed_count=conn_meta.get("failed_count", 0),
                        timeout_count=conn_meta.get("timeout_count", 0),
                        unsupported_count=conn_meta.get("unsupported_count", 0),
                        pass_rate_percent=conn_meta.get("pass_rate_percent", 0.0),
                        tests=conn_meta.get("tests", []),
                        matrix=conn_meta.get("matrix", {"device_names": [], "cells": []}),
                        device_diagnostics=conn_meta.get("device_diagnostics", []),
                        started_at=conn_meta.get("started_at"),
                        completed_at=conn_meta.get("completed_at"),
                        duration_seconds=conn_meta.get("duration_seconds", 0.0),
                        message=conn_meta.get("message", "Loaded from persisted metadata."),
                    )

        # Default idle state
        return ConnectivityStatusResponse(
            project_id=project_id,
            run_id="none",
            status="idle",
            total_tests=0,
            passed_count=0,
            failed_count=0,
            timeout_count=0,
            unsupported_count=0,
            pass_rate_percent=0.0,
            tests=[],
            matrix=ConnectivityMatrix(device_names=[], cells=[]),
            device_diagnostics=[],
            message="No network connectivity tests executed yet.",
        )

    def _persist_to_db(self, project_id: str, run_dict: Dict[str, Any], db: Session):
        """Save execution data into project metadata and maintain run history."""
        try:
            project = db.query(Project).filter(Project.id == project_id).first()
            if not project:
                return

            topo = project.topology_data or {}
            meta = topo.get("metadata", {})
            existing_conn = meta.get("packet_tracer_connectivity", {})
            history = existing_conn.get("history", [])

            # Preserve compact summary of previous run
            if existing_conn.get("run_id") and existing_conn.get("run_id") != run_dict["run_id"]:
                history.append({
                    "run_id": existing_conn.get("run_id"),
                    "status": existing_conn.get("status"),
                    "passed_count": existing_conn.get("passed_count"),
                    "total_tests": existing_conn.get("total_tests"),
                    "pass_rate_percent": existing_conn.get("pass_rate_percent"),
                    "completed_at": existing_conn.get("completed_at"),
                })
                # Keep last 5 runs in history
                history = history[-5:]

            record = {
                "run_id": run_dict["run_id"],
                "status": run_dict["status"],
                "total_tests": run_dict["total_tests"],
                "passed_count": run_dict["passed_count"],
                "failed_count": run_dict["failed_count"],
                "timeout_count": run_dict["timeout_count"],
                "unsupported_count": run_dict["unsupported_count"],
                "pass_rate_percent": run_dict["pass_rate_percent"],
                "tests": [t.model_dump() if hasattr(t, "model_dump") else t for t in run_dict["tests"]],
                "matrix": run_dict["matrix"].model_dump() if hasattr(run_dict["matrix"], "model_dump") else run_dict["matrix"],
                "device_diagnostics": [d.model_dump() if hasattr(d, "model_dump") else d for d in run_dict["device_diagnostics"]],
                "started_at": run_dict["started_at"].isoformat() if run_dict["started_at"] else None,
                "completed_at": run_dict["completed_at"].isoformat() if run_dict["completed_at"] else None,
                "duration_seconds": run_dict["duration_seconds"],
                "message": run_dict["message"],
                "history": history,
            }

            meta["packet_tracer_connectivity"] = record
            topo["metadata"] = meta
            project.topology_data = topo
            db.commit()
            logger.info(f"Persisted network connectivity results for project {project_id}.")
        except Exception as e:
            logger.error(f"Failed to persist connectivity results for project {project_id}: {e}")
            db.rollback()


# Global tracker singleton
connectivity_tracker = ConnectivityTracker()


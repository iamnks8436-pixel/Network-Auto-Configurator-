"""Process lifecycle management for Cisco Packet Tracer."""
import os
import sys
import time
import socket
import subprocess
import csv
import io
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple
from app.core.logging import logger
from app.schemas.packet_tracer import PacketTracerProcessStatus


class PacketTracerProcessManager:
    """Manages spawning, tracking, and stopping local Packet Tracer processes."""

    def __init__(self):
        self._active_proc: Optional[subprocess.Popen] = None
        self._active_pid: Optional[int] = None
        self._active_port: int = 39000
        self._launch_time: Optional[datetime] = None

    def get_process_status(self, ipc_port: int = 39000) -> PacketTracerProcessStatus:
        """Query current execution state and IPC socket availability."""
        running_pids = self.find_running_pids()
        is_running = len(running_pids) > 0

        # Check if our tracked process is still active
        if self._active_pid is not None and self._active_pid not in running_pids:
            # Tracked process has exited
            self._active_pid = None
            self._active_proc = None

        ipc_listening = self.is_port_listening(ipc_port)

        return PacketTracerProcessStatus(
            is_running=is_running,
            running_pids=running_pids,
            launched_by_nac=(self._active_pid is not None),
            active_pid=self._active_pid,
            ipc_port=ipc_port,
            ipc_listening=ipc_listening,
        )

    def launch(
        self,
        executable_path: str,
        target_file: Optional[str] = None,
        ipc_port: int = 39000,
        no_gui: bool = False,
        timeout_seconds: int = 15,
    ) -> Tuple[bool, Optional[int], str]:
        """Safely launch Packet Tracer as an independent process.

        Returns (success, pid, message).
        """
        exe = Path(executable_path)
        if not exe.is_file():
            msg = f"Cannot launch: Packet Tracer executable not found at '{executable_path}'."
            logger.error(msg)
            return False, None, msg

        # If already running an instance tracked by NAC, report it
        if self._active_pid is not None and self._active_pid in self.find_running_pids():
            msg = f"Packet Tracer is already running under NAC control (PID {self._active_pid})."
            logger.info(msg)
            return True, self._active_pid, msg

        # Prepare CLI command arguments
        cmd: List[str] = [str(exe.resolve())]

        if ipc_port:
            cmd.extend(["--ipc-port", str(ipc_port)])

        if no_gui:
            cmd.append("--no-gui")

        if target_file:
            tf = Path(target_file)
            if tf.is_file():
                cmd.append(str(tf.resolve()))
            else:
                msg = f"Target file '{target_file}' not found; launching without preloaded file."
                logger.warning(msg)

        logger.info(f"Launching Packet Tracer: {' '.join(cmd)}")

        try:
            creationflags = 0
            if sys.platform == "win32":
                # DETACHED_PROCESS (0x00000008) + CREATE_NEW_PROCESS_GROUP (0x00000200)
                # Ensures the GUI process does not block the FastAPI server or share console handles.
                creationflags = 0x00000008 | 0x00000200

            proc = subprocess.Popen(
                cmd,
                creationflags=creationflags,
                close_fds=(sys.platform != "win32"),
            )

            # Wait briefly to ensure it did not immediately crash
            start_time = time.time()
            alive = False
            while time.time() - start_time < min(timeout_seconds, 3.0):
                if proc.poll() is not None:
                    # Process died immediately
                    exit_code = proc.returncode
                    msg = f"Packet Tracer process exited immediately with code {exit_code}."
                    logger.error(msg)
                    return False, None, msg
                time.sleep(0.3)

            # Process is running
            self._active_proc = proc
            self._active_pid = proc.pid
            self._active_port = ipc_port
            self._launch_time = datetime.now(timezone.utc)

            msg = f"Packet Tracer launched successfully (PID {proc.pid}, IPC port {ipc_port})."
            logger.info(msg)
            return True, proc.pid, msg

        except Exception as e:
            msg = f"Failed to spawn Packet Tracer process: {str(e)}"
            logger.error(msg)
            return False, None, msg

    def terminate(self, pid: Optional[int] = None, force: bool = True) -> Tuple[bool, List[int], str]:
        """Safely terminate a Packet Tracer instance.

        If pid is None, terminates the NAC-managed process.
        Returns (success, terminated_pids, message).
        """
        target_pid = pid or self._active_pid
        if not target_pid:
            # Check if any Packet Tracer is running
            running = self.find_running_pids()
            if not running:
                return True, [], "No active Packet Tracer processes found to terminate."
            target_pid = running[0]

        logger.info(f"Terminating Packet Tracer PID {target_pid} (force={force})")
        terminated: List[int] = []

        try:
            if sys.platform == "win32":
                # Use taskkill to cleanly end the process tree
                args = ["taskkill", "/pid", str(target_pid), "/t"]
                if force:
                    args.append("/f")
                res = subprocess.run(args, capture_output=True, text=True, check=False)
                if res.returncode == 0 or "SUCCESS" in res.stdout:
                    terminated.append(target_pid)
                else:
                    logger.warning(f"taskkill output: {res.stdout} {res.stderr}")
                    # Fallback to direct proc kill if it's our handle
                    if self._active_proc and self._active_proc.pid == target_pid:
                        self._active_proc.kill()
                        terminated.append(target_pid)
            else:
                if self._active_proc and self._active_proc.pid == target_pid:
                    self._active_proc.kill()
                    terminated.append(target_pid)
                else:
                    subprocess.run(["kill", "-9", str(target_pid)], check=False)
                    terminated.append(target_pid)

            if target_pid == self._active_pid:
                self._active_pid = None
                self._active_proc = None

            msg = f"Successfully terminated Packet Tracer process {target_pid}."
            return True, terminated, msg

        except Exception as e:
            msg = f"Error terminating Packet Tracer process {target_pid}: {str(e)}"
            logger.error(msg)
            return False, terminated, msg

    @staticmethod
    def find_running_pids() -> List[int]:
        """Query the operating system for running PacketTracer processes."""
        pids: List[int] = []
        if sys.platform == "win32":
            try:
                res = subprocess.run(
                    ["tasklist", "/fi", "IMAGENAME eq PacketTracer.exe", "/fo", "csv", "/nh"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                reader = csv.reader(io.StringIO(res.stdout))
                for row in reader:
                    if len(row) >= 2 and "packettracer" in row[0].lower():
                        try:
                            pids.append(int(row[1]))
                        except ValueError:
                            pass
            except Exception as e:
                logger.debug(f"Failed to query tasklist for Packet Tracer: {e}")
        else:
            try:
                res = subprocess.run(["pgrep", "-f", "PacketTracer"], capture_output=True, text=True, check=False)
                for line in res.stdout.strip().splitlines():
                    if line.strip().isdigit():
                        pids.append(int(line.strip()))
            except Exception:
                pass
        return pids

    @staticmethod
    def is_port_listening(port: int, host: str = "127.0.0.1", timeout: float = 0.5) -> bool:
        """Check if a TCP port is currently open and listening."""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(timeout)
                res = s.connect_ex((host, port))
                return res == 0
        except Exception:
            return False


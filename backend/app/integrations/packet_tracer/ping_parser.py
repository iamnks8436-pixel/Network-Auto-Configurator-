"""Parser for Cisco Packet Tracer ping and traceroute command output."""
import re
from typing import Dict, Any, List, Optional
from app.schemas.packet_tracer import ConnectivityHopInfo


def parse_ping_output(raw_output: str) -> Dict[str, Any]:
    """Parse output from either Windows PC/Server Command Prompt or Cisco IOS ping.

    Returns:
        {
            "status": "passed" | "failed" | "timeout" | "unsupported",
            "packets_sent": int,
            "packets_received": int,
            "packet_loss_percent": float,
            "min_rtt_ms": Optional[float],
            "avg_rtt_ms": Optional[float],
            "max_rtt_ms": Optional[float],
            "summary": str,
        }
    """
    if not raw_output or not raw_output.strip():
        return {
            "status": "timeout",
            "packets_sent": 0,
            "packets_received": 0,
            "packet_loss_percent": 100.0,
            "min_rtt_ms": None,
            "avg_rtt_ms": None,
            "max_rtt_ms": None,
            "summary": "No response received within timeout window.",
        }

    # 1. Detect Cisco IOS Router / Switch ping output format
    # "Success rate is 100 percent (5/5), round-trip min/avg/max = 0/0/0 ms"
    cisco_match = re.search(
        r"Success rate is\s+(\d+)\s+percent\s+\((\d+)/(\d+)\)",
        raw_output,
        re.IGNORECASE,
    )
    if cisco_match:
        success_pct = float(cisco_match.group(1))
        rx = int(cisco_match.group(2))
        sent = int(cisco_match.group(3))
        loss_pct = round(100.0 - success_pct, 1)

        min_rtt, avg_rtt, max_rtt = None, None, None
        rtt_match = re.search(r"round-trip min/avg/max\s*=\s*(\d+)/(\d+)/(\d+)", raw_output, re.IGNORECASE)
        if rtt_match:
            min_rtt = float(rtt_match.group(1))
            avg_rtt = float(rtt_match.group(2))
            max_rtt = float(rtt_match.group(3))

        status = "passed" if rx > 0 and loss_pct < 50.0 else "failed"
        return {
            "status": status,
            "packets_sent": sent,
            "packets_received": rx,
            "packet_loss_percent": loss_pct,
            "loss_percent": loss_pct,
            "min_rtt_ms": min_rtt,
            "avg_rtt_ms": avg_rtt,
            "max_rtt_ms": max_rtt,
            "summary": f"Cisco IOS Ping: {rx}/{sent} replies received ({loss_pct}% loss)",
        }

    # 2. Detect Windows PC / Server Command Prompt format
    # "Packets: Sent = 4, Received = 4, Lost = 0 (0% loss)"
    win_match = re.search(
        r"Packets:\s*Sent\s*=\s*(\d+),\s*Received\s*=\s*(\d+),\s*Lost\s*=\s*(\d+)\s*\(([\d\.]+)%\s*loss\)",
        raw_output,
        re.IGNORECASE,
    )
    if win_match:
        sent = int(win_match.group(1))
        rx = int(win_match.group(2))
        lost = int(win_match.group(3))
        loss_pct = float(win_match.group(4))

        min_rtt, max_rtt, avg_rtt = None, None, None
        win_rtt = re.search(
            r"Minimum\s*=\s*(\d+)ms,\s*Maximum\s*=\s*(\d+)ms,\s*Average\s*=\s*(\d+)ms",
            raw_output,
            re.IGNORECASE,
        )
        if win_rtt:
            min_rtt = float(win_rtt.group(1))
            max_rtt = float(win_rtt.group(2))
            avg_rtt = float(win_rtt.group(3))

        status = "passed" if rx > 0 and loss_pct < 50.0 else "failed"
        return {
            "status": status,
            "packets_sent": sent,
            "packets_received": rx,
            "packet_loss_percent": loss_pct,
            "loss_percent": loss_pct,
            "min_rtt_ms": min_rtt,
            "avg_rtt_ms": avg_rtt,
            "max_rtt_ms": max_rtt,
            "summary": f"Host Ping: {rx}/{sent} replies received ({loss_pct}% loss)",
        }

    # 3. Check for specific failure signatures
    if "Request timed out" in raw_output or "timed out" in raw_output.lower():
        return {
            "status": "timeout",
            "packets_sent": 4,
            "packets_received": 0,
            "packet_loss_percent": 100.0,
            "loss_percent": 100.0,
            "min_rtt_ms": None,
            "avg_rtt_ms": None,
            "max_rtt_ms": None,
            "summary": "Request timed out: No replies received from destination.",
        }

    if "Destination host unreachable" in raw_output:
        return {
            "status": "failed",
            "packets_sent": 4,
            "packets_received": 0,
            "packet_loss_percent": 100.0,
            "loss_percent": 100.0,
            "min_rtt_ms": None,
            "avg_rtt_ms": None,
            "max_rtt_ms": None,
            "summary": "Destination host unreachable.",
        }

    if "Bad IP address" in raw_output or "Invalid command" in raw_output:
        return {
            "status": "failed",
            "packets_sent": 0,
            "packets_received": 0,
            "packet_loss_percent": 100.0,
            "loss_percent": 100.0,
            "min_rtt_ms": None,
            "avg_rtt_ms": None,
            "max_rtt_ms": None,
            "summary": "Invalid ping syntax or unresolvable address.",
        }

    # Fallback heuristic: check for 'Reply from'
    replies = re.findall(r"Reply from\s+([\d\.]+):", raw_output, re.IGNORECASE)
    if replies:
        rx = len(replies)
        sent = max(rx, 4)
        loss = round((1.0 - (rx / sent)) * 100.0, 1)
        return {
            "status": "passed" if rx > 0 else "failed",
            "packets_sent": sent,
            "packets_received": rx,
            "packet_loss_percent": loss,
            "loss_percent": loss,
            "min_rtt_ms": 0.0,
            "avg_rtt_ms": 0.0,
            "max_rtt_ms": 0.0,
            "summary": f"Host Ping: {rx} replies received",
        }

    return {
        "status": "unsupported",
        "packets_sent": 0,
        "packets_received": 0,
        "packet_loss_percent": 100.0,
        "loss_percent": 100.0,
        "min_rtt_ms": None,
        "avg_rtt_ms": None,
        "max_rtt_ms": None,
        "summary": "Could not parse ping output format.",
    }


def parse_traceroute_output(raw_output: str) -> List[ConnectivityHopInfo]:
    """Parse hop-by-hop traceroute / tracert output into structured hops.

    Example line:
      1   0 ms      0 ms      0 ms      192.168.1.1
    """
    hops: List[ConnectivityHopInfo] = []
    if not raw_output:
        return hops

    for line in raw_output.splitlines():
        line_clean = line.strip()
        # Windows tracert format: "1   <1 ms      0 ms      0 ms      192.168.1.1"
        match = re.search(r"^\s*(\d+)\s+(?:(?:<|\*|\d+)\s*ms\s+)*(?:(\d+)\s*ms\s+)?([\d\.]+)", line_clean)
        if match:
            hop_num = int(match.group(1))
            latency = float(match.group(2)) if match.group(2) else 0.0
            ip_str = match.group(3)
            hops.append(
                ConnectivityHopInfo(
                    hop_number=hop_num,
                    latency_ms=latency,
                    ip_address=ip_str,
                )
            )

    return hops


class PingParser:
    """Convenience class providing static parsing methods for ping and traceroute."""

    @staticmethod
    def parse_ping(raw_output: str) -> Dict[str, Any]:
        return parse_ping_output(raw_output)

    @staticmethod
    def parse_pc_ping(raw_output: str) -> Dict[str, Any]:
        return parse_ping_output(raw_output)

    @staticmethod
    def parse_cisco_ping(raw_output: str) -> Dict[str, Any]:
        return parse_ping_output(raw_output)

    @staticmethod
    def parse_traceroute(raw_output: str) -> Dict[str, Any]:
        hops = parse_traceroute_output(raw_output)
        target_reached = "trace complete" in raw_output.lower() or len(hops) > 0
        return {
            "target_reached": target_reached,
            "hops": [
                {
                    "hop_number": h.hop_number,
                    "ip_address": h.ip_address,
                    "latency_ms": h.latency_ms,
                    "resolved_device": h.resolved_device,
                }
                for h in hops
            ],
            "raw_output": raw_output,
        }

        return {
            "target_reached": target_reached,
            "hops": [
                {
                    "hop_number": h.hop_number,
                    "ip_address": h.ip_address,
                    "latency_ms": h.latency_ms,
                    "resolved_device": h.resolved_device,
                }
                for h in hops
            ],
            "raw_output": raw_output,
        }


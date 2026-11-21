"""Connectivity test planner generating structured network validation blueprints from UNTM topology."""
from typing import Dict, List, Any, Optional, Set, Tuple
from sqlalchemy.orm import Session
from app.core.logging import logger
from app.models.project import Project
from app.schemas.packet_tracer import (
    ConnectivityTestItem,
    ConnectivityMatrix,
    ConnectivityMatrixCell,
    ConnectivityPreviewResponse,
)


class ConnectivityPlanner:
    """Plans comprehensive, categorized network reachability tests from UNTM topology."""

    @staticmethod
    def plan_connectivity_tests(
        project_id: str,
        db: Session,
        include_traceroute: bool = True,
    ) -> ConnectivityPreviewResponse:
        """Analyze project topology and produce an ordered suite of connectivity validation tests."""
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise ValueError(f"Project with ID '{project_id}' not found.")

        topo = project.topology_data or {}
        devices = topo.get("devices", [])
        connections = topo.get("connections", [])
        meta = topo.get("metadata", {})
        config_meta = meta.get("packet_tracer_config", {})
        built_meta = meta.get("packet_tracer_build", {})
        link_meta = meta.get("packet_tracer_links", {})

        ipc_ready = True
        devices_ready = built_meta.get("status") == "completed"
        links_ready = link_meta.get("status") == "completed"
        warnings: List[str] = []

        if not devices_ready:
            warnings.append("Devices have not been instantiated in Packet Tracer yet. Build devices first (Task 08).")
        if not links_ready:
            warnings.append("Cables and links have not been connected in Packet Tracer yet. Build links first (Task 09).")
        if config_meta.get("status") != "completed":
            warnings.append("Network configuration has not been applied yet. Apply configuration first (Task 10).")

        # Map devices by UNTM ID and by hostname/PT name
        device_lookup = {str(d.get("id")): d for d in devices}
        built_mappings = built_meta.get("mappings", {})

        # Extract addressing details from config_meta devices
        # device_configs: Dict[untm_id, {ip: str, gateway: str, interfaces: list, ...}]
        configured_devices = config_meta.get("devices", [])
        config_map: Dict[str, Dict[str, Any]] = {}
        for cd in configured_devices:
            u_id = str(cd.get("untm_device_id"))
            config_map[u_id] = cd

        tests: List[ConnectivityTestItem] = []
        categories_found: Set[str] = set()

        # Helper to get device info
        def get_dev_info(dev_id: str) -> Tuple[str, str, Optional[str], Optional[str]]:
            d = device_lookup.get(dev_id, {})
            h = d.get("hostname", dev_id)
            r = str(d.get("device_role", "unknown")).lower()
            pt_name = built_mappings.get(dev_id, {}).get("pt_final_name") or h
            c_info = config_map.get(dev_id, {})
            gw = c_info.get("default_gateway")

            # Find primary IP
            ip = None
            if c_info.get("interfaces"):
                for ifc in c_info["interfaces"]:
                    if ifc.get("ip_address") and ifc.get("ip_address") != "0.0.0.0":
                        ip = ifc["ip_address"]
                        break
            return h, pt_name, r, ip

        # Separate endpoints into routers, switches, end hosts (PCs, Servers)
        routers = [d for d in devices if "router" in str(d.get("device_role", "")).lower()]
        switches = [d for d in devices if "switch" in str(d.get("device_role", "")).lower()]
        hosts = [
            d for d in devices
            if any(k in str(d.get("device_role", "")).lower() for k in ["pc", "host", "server"])
        ]

        # ----------------------------------------------------------------------
        # CATEGORY B: Default Gateway Connectivity
        # ----------------------------------------------------------------------
        for h in hosts:
            h_id = str(h.get("id"))
            h_host, h_pt, h_role, h_ip = get_dev_info(h_id)
            c_info = config_map.get(h_id, {})
            gw_ip = c_info.get("default_gateway")

            if gw_ip and h_ip:
                # Find which router owns this gateway IP
                gw_dev_id, gw_dev_name = None, "Default-Gateway"
                for r in routers:
                    r_id = str(r.get("id"))
                    rc = config_map.get(r_id, {})
                    for ifc in rc.get("interfaces", []):
                        if ifc.get("ip_address") == gw_ip:
                            gw_dev_id = r_id
                            gw_dev_name = r.get("hostname", r_id)
                            break
                    if gw_dev_id:
                        break

                tests.append(
                    ConnectivityTestItem(
                        test_id=f"test_gw_{h_pt}",
                        category="default_gateway",
                        test_type="ping",
                        source_device_id=h_id,
                        source_device_name=h_pt,
                        source_device_role=h_role,
                        source_ip=h_ip,
                        target_device_id=gw_dev_id or "unknown",
                        target_device_name=gw_dev_name,
                        target_device_role="router",
                        target_ip=gw_ip,
                        command=f"ping {gw_ip}",
                        expected_path=[h_pt, gw_dev_name],
                        status="pending",
                    )
                )
                categories_found.add("default_gateway")

        # ----------------------------------------------------------------------
        # CATEGORY D: Router-to-Router Point-to-Point Connectivity
        # ----------------------------------------------------------------------
        for i in range(len(routers)):
            for j in range(i + 1, len(routers)):
                r1_id = str(routers[i].get("id"))
                r2_id = str(routers[j].get("id"))
                r1_host, r1_pt, r1_role, _ = get_dev_info(r1_id)
                r2_host, r2_pt, r2_role, _ = get_dev_info(r2_id)

                # Check if directly connected by a connection
                direct_conn = False
                for c in connections:
                    s = str(c.get("source_device_id"))
                    t = str(c.get("target_device_id") or c.get("destination_device_id"))
                    if (s == r1_id and t == r2_id) or (s == r2_id and t == r1_id):
                        direct_conn = True
                        break

                if direct_conn:
                    # Find peer IPs on the shared P2P subnet
                    rc1 = config_map.get(r1_id, {})
                    rc2 = config_map.get(r2_id, {})
                    p2p_ip1, p2p_ip2 = None, None

                    for ifc1 in rc1.get("interfaces", []):
                        ip1 = ifc1.get("ip_address")
                        for ifc2 in rc2.get("interfaces", []):
                            ip2 = ifc2.get("ip_address")
                            if ip1 and ip2 and ".".join(ip1.split(".")[:3]) == ".".join(ip2.split(".")[:3]):
                                p2p_ip1, p2p_ip2 = ip1, ip2
                                break
                        if p2p_ip1:
                            break

                    if p2p_ip1 and p2p_ip2:
                        # Forward test: R1 -> R2
                        tests.append(
                            ConnectivityTestItem(
                                test_id=f"test_p2p_{r1_pt}_{r2_pt}",
                                category="router_p2p",
                                test_type="ping",
                                source_device_id=r1_id,
                                source_device_name=r1_pt,
                                source_device_role=r1_role,
                                source_ip=p2p_ip1,
                                target_device_id=r2_id,
                                target_device_name=r2_pt,
                                target_device_role=r2_role,
                                target_ip=p2p_ip2,
                                command=f"ping {p2p_ip2}",
                                expected_path=[r1_pt, r2_pt],
                                status="pending",
                            )
                        )
                        # Reverse test: R2 -> R1
                        tests.append(
                            ConnectivityTestItem(
                                test_id=f"test_p2p_{r2_pt}_{r1_pt}",
                                category="router_p2p",
                                test_type="ping",
                                source_device_id=r2_id,
                                source_device_name=r2_pt,
                                source_device_role=r2_role,
                                source_ip=p2p_ip2,
                                target_device_id=r1_id,
                                target_device_name=r1_pt,
                                target_device_role=r1_role,
                                target_ip=p2p_ip1,
                                command=f"ping {p2p_ip1}",
                                expected_path=[r2_pt, r1_pt],
                                status="pending",
                            )
                        )
                        categories_found.add("router_p2p")

        # ----------------------------------------------------------------------
        # CATEGORY E: Server Reachability (Clients to Servers)
        # ----------------------------------------------------------------------
        client_pcs = [h for h in hosts if "pc" in str(h.get("device_role", "")).lower()]
        servers = [h for h in hosts if "server" in str(h.get("device_role", "")).lower()]

        for pc in client_pcs:
            pc_id = str(pc.get("id"))
            pc_host, pc_pt, pc_role, pc_ip = get_dev_info(pc_id)

            for srv in servers:
                srv_id = str(srv.get("id"))
                srv_host, srv_pt, srv_role, srv_ip = get_dev_info(srv_id)

                if pc_ip and srv_ip:
                    # Ping test
                    tests.append(
                        ConnectivityTestItem(
                            test_id=f"test_srv_{pc_pt}_{srv_pt}",
                            category="server_reachability",
                            test_type="ping",
                            source_device_id=pc_id,
                            source_device_name=pc_pt,
                            source_device_role=pc_role,
                            source_ip=pc_ip,
                            target_device_id=srv_id,
                            target_device_name=srv_pt,
                            target_device_role=srv_role,
                            target_ip=srv_ip,
                            command=f"ping {srv_ip}",
                            expected_path=[pc_pt, "Network-Core", srv_pt],
                            status="pending",
                        )
                    )
                    # Traceroute test if requested
                    if include_traceroute:
                        tests.append(
                            ConnectivityTestItem(
                                test_id=f"test_tracert_{pc_pt}_{srv_pt}",
                                category="inter_subnet",
                                test_type="traceroute",
                                source_device_id=pc_id,
                                source_device_name=pc_pt,
                                source_device_role=pc_role,
                                source_ip=pc_ip,
                                target_device_id=srv_id,
                                target_device_name=srv_pt,
                                target_device_role=srv_role,
                                target_ip=srv_ip,
                                command=f"tracert {srv_ip}",
                                expected_path=[pc_pt, "Network-Core", srv_pt],
                                status="pending",
                            )
                        )
                        categories_found.add("inter_subnet")

                    categories_found.add("server_reachability")

        # ----------------------------------------------------------------------
        # CATEGORY C: Router-to-Server Inter-Subnet Reachability
        # ----------------------------------------------------------------------
        for r in routers:
            r_id = str(r.get("id"))
            r_host, r_pt, r_role, r_ip = get_dev_info(r_id)

            for srv in servers:
                srv_id = str(srv.get("id"))
                srv_host, srv_pt, srv_role, srv_ip = get_dev_info(srv_id)

                # If server is not directly on this router's interface, test route reachability
                if r_ip and srv_ip:
                    # Check if already directly connected
                    rc = config_map.get(r_id, {})
                    is_direct = any(".".join(ifc.get("ip_address", "").split(".")[:3]) == ".".join(srv_ip.split(".")[:3]) for ifc in rc.get("interfaces", []))
                    if not is_direct:
                        tests.append(
                            ConnectivityTestItem(
                                test_id=f"test_r_to_srv_{r_pt}_{srv_pt}",
                                category="inter_subnet",
                                test_type="ping",
                                source_device_id=r_id,
                                source_device_name=r_pt,
                                source_device_role=r_role,
                                source_ip=r_ip,
                                target_device_id=srv_id,
                                target_device_name=srv_pt,
                                target_device_role=srv_role,
                                target_ip=srv_ip,
                                command=f"ping {srv_ip}",
                                expected_path=[r_pt, "Next-Hop-Router", srv_pt],
                                status="pending",
                            )
                        )
                        categories_found.add("inter_subnet")

        # ----------------------------------------------------------------------
        # CATEGORY A: Local Subnet / Switch Management Connectivity
        # ----------------------------------------------------------------------
        for sw in switches:
            sw_id = str(sw.get("id"))
            sw_host, sw_pt, sw_role, sw_ip = get_dev_info(sw_id)
            c_info = config_map.get(sw_id, {})
            gw = c_info.get("default_gateway")

            if sw_ip and gw:
                tests.append(
                    ConnectivityTestItem(
                        test_id=f"test_mgmt_{sw_pt}_gw",
                        category="local_subnet",
                        test_type="ping",
                        source_device_id=sw_id,
                        source_device_name=sw_pt,
                        source_device_role=sw_role,
                        source_ip=sw_ip,
                        target_device_id="gateway",
                        target_device_name="LAN-Gateway",
                        target_device_role="router",
                        target_ip=gw,
                        command=f"ping {gw}",
                        expected_path=[sw_pt, "LAN-Gateway"],
                        status="pending",
                    )
                )
                categories_found.add("local_subnet")

        # Build initial NxN connectivity matrix template
        all_dev_names = [built_mappings.get(str(d.get("id")), {}).get("pt_final_name") or d.get("hostname") for d in devices]
        cells: List[ConnectivityMatrixCell] = []
        for s_name in all_dev_names:
            for t_name in all_dev_names:
                if s_name == t_name:
                    cells.append(ConnectivityMatrixCell(source_device=s_name, target_device=t_name, status="pass", loss_percent=0.0, rtt_avg_ms=0.0))
                else:
                    cells.append(ConnectivityMatrixCell(source_device=s_name, target_device=t_name, status="not_tested"))

        matrix = ConnectivityMatrix(device_names=all_dev_names, cells=cells, pass_rate_percent=0.0)

        return ConnectivityPreviewResponse(
            project_id=project_id,
            project_name=project.name,
            ipc_ready=ipc_ready,
            devices_ready=devices_ready,
            links_ready=links_ready,
            total_tests=len(tests),
            categories=sorted(list(categories_found)),
            tests=tests,
            matrix=matrix,
            warnings=warnings,
        )


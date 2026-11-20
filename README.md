# Network Auto-Configurator (NAC)

Network Auto-Configurator (NAC) is a local-first network automation platform designed to understand network topologies, generate valid device configurations, deploy them to supported network simulation environments (Cisco Packet Tracer, PNETLab), and verify connectivity.

---

## Current Development Scope: Phase 1 (Topology Intelligence)

> **SAFETY NOTICE (Phase 1 Safe Mode)**:
> Automated device deployment and active external network pushes are strictly disabled. All processing, topology extraction, and UNTM representations run locally on your workstation with zero external cloud dependencies and no API keys required.

### Supported Platforms
- **Universal Network Topology Model (UNTM)**: agnostically models devices, interfaces, links, IP addressing, and visual layout.
- **Cisco Packet Tracer**: export/import model foundation.
- **PNETLab**: `.unl` project file parsing foundation.
- **Topology Screenshot Vision**: local image/diagram recognition prep.

---

## Technology Stack

- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS, React Flow (`@xyflow/react`), Lucide React.
- **Backend**: Python 3.14+, FastAPI, Pydantic v2, SQLAlchemy, SQLite, NetworkX, Jinja2.
- **Testing**: Pytest, FastAPI TestClient.

---

## Project Structure

```text
network-auto-configurator/
├── .gitignore
├── .env.example
├── README.md
├── requirements.txt
├── backend/
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── app/
│   │   ├── main.py                  # FastAPI application entrypoint
│   │   ├── core/                    # App configuration, logging & masking
│   │   ├── db/                      # SQLite engine, session & declarative base
│   │   ├── models/                  # SQLAlchemy ORM models (Project)
│   │   ├── schemas/                 # Pydantic schemas (Project, UNTM)
│   │   └── api/                     # REST API routers & endpoints
│   └── tests/                       # Pytest test suite (health, projects)
└── frontend/
    ├── package.json
    ├── vite.config.ts               # Vite bundler + API dev proxy
    ├── tailwind.config.js           # Dark network operations center theme
    ├── src/
    │   ├── api/                     # Typed API client
    │   ├── types/                   # TypeScript interfaces (Project, UNTM)
    │   ├── components/              # Layout, StatCards, React Flow Canvas
    │   ├── pages/                   # Dashboard, NewProject, Topology, Inventory, Settings
    │   ├── App.tsx                  # Root navigation & application shell
    │   └── main.tsx
    └── dist/                        # Production build output
```

---

## Running on Windows (Step-by-Step Instructions)

### Prerequisites
- **Python 3.11+** (tested with Python 3.14)
- **Node.js 18+** & **npm** (tested with Node v22.19)
- **Windows PowerShell**

---

### Step 1: Backend Setup & Execution

Open a PowerShell terminal in the project root:

```powershell
# Navigate to project root
cd d:\network-auto-configurator

# Create Python virtual environment
python -m venv .venv

# Activate the virtual environment
.\.venv\Scripts\Activate.ps1

# Install backend dependencies
pip install -r backend/requirements.txt

# Run backend tests to verify health
pytest backend/tests

# Start the FastAPI backend server
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

Backend will be accessible at:
- **API Root**: `http://127.0.0.1:8000/`
- **Health Check**: `http://127.0.0.1:8000/api/health`
- **Interactive Swagger Docs**: `http://127.0.0.1:8000/docs`

---

### Step 2: Frontend Setup & Execution

Open a second PowerShell terminal in the project root:

```powershell
# Navigate to frontend directory
cd d:\network-auto-configurator\frontend

# Install npm packages
npm install

# Start the Vite development server
npm run dev
```

Frontend will be accessible at:
- **Web Dashboard**: `http://localhost:5173/`

---

## API Endpoints (Phase 1: Task 01, Task 02, & Task 03)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Service and SQLite database connectivity status |
| `GET` | `/api/projects` | List all network projects |
| `POST` | `/api/projects` | Create a new project with optional UNTM topology |
| `GET` | `/api/projects/{id}` | Retrieve specific project details and topology data |
| `PUT` | `/api/projects/{id}` | Update project metadata or UNTM canvas state |
| `DELETE` | `/api/projects/{id}` | Delete a project and clean up associated stored files |
| `GET` | `/api/projects/summary/dashboard` | Dashboard metrics (total, uploaded, devices, recent) |
| `POST` | `/api/projects/{id}/uploads` | Upload and store topology file (`.png`, `.jpg`, `.jpeg`, `.unl`, `.pkt`) |
| `GET` | `/api/projects/{id}/uploads` | List all uploaded files associated with a project |
| `GET` | `/api/uploads/{upload_id}` | Retrieve metadata for an uploaded file |
| `DELETE` | `/api/uploads/{upload_id}` | Delete an upload and permanently remove its stored file |
| `POST` | `/api/topology/validate` | Deterministic UNTM validation against addressing, graph, and reference rules |
| `GET` | `/api/projects/{id}/validate` | Validate stored topology for a specific project |

---

## Universal Network Topology Model (UNTM v1.1.0)

All platforms (Packet Tracer, PNETLab, screenshot analysis, manual design) normalize into the vendor-agnostic UNTM schema:

```json
{
  "schema_version": "1.1.0",
  "name": "Enterprise-Backbone",
  "source_platform": "manual",
  "devices": [
    {
      "id": "R1",
      "hostname": "Core-R1",
      "device_role": "router",
      "vendor": "Cisco",
      "model": "2911",
      "platform": "cisco_ios",
      "management_ip": "10.255.0.1",
      "position": { "x": 180, "y": 180 },
      "interfaces": [
        {
          "id": "Gi0/0",
          "name": "GigabitEthernet0/0",
          "interface_type": "physical",
          "ipv4_address": "10.0.0.1",
          "ipv4_prefix_len": 30,
          "admin_state": "up",
          "operational_state": "up"
        }
      ]
    }
  ],
  "connections": [
    {
      "id": "c1",
      "source_device_id": "R1",
      "source_interface": "Gi0/0",
      "destination_device_id": "R2",
      "destination_interface": "Gi0/0",
      "link_type": "gigabit_ethernet",
      "network_segment": "10.0.0.0/30",
      "is_unresolved": false
    }
  ]
}
```
          "enabled": true
        }
      ]
    }
  ],
  "connections": [
    {
      "id": "c1",
      "source_device_id": "R1",
      "source_interface": "Gi0/0",
      "target_device_id": "R2",
      "target_interface": "Gi0/0",
      "link_type": "gigabit_ethernet",
      "subnet": "10.0.0.0/30"
    }
  ]
}
```

---

## PNETLab (.unl) Topology Import Engine (Task 04)

Network Auto-Configurator includes a native, secure PNETLab `.unl` XML parser (`backend/app/importers/pnetlab_parser.py`) and import engine (`backend/app/services/import_service.py`).

### Key Capabilities:
- **Safe XML Parsing**: Built with `defusedxml` and strict text scanning to block XML Entity Expansion (Billion Laughs) and XXE attacks. Enforces 10 MB payload limits.
- **Node & Template Mapping**:
  - `vios`, `cisco_router`, `csr1000v`, `vyos`, `mikrotik` → `router`
  - `viosl2`, `cisco_switch`, `iol-l2` → `switch_l2`
  - `nexus`, `nxos`, `layer3-switch` → `switch_l3`
  - `asav`, `fortinet`, `paloalto`, `pfsense` → `firewall`
  - `vpc`, `vpcs`, `windows` → `pc_host`
  - `docker`, `linux`, `ubuntu` → `server`
  - `cloud`, `internet`, `nat` → `cloud`
  - Unrecognized templates default deterministically to `unknown` without guessing.
- **Interconnect Reconstruction**:
  - Point-to-Point links: Converts 2-endpoint PNETLab networks to direct `ConnectionModel` instances.
  - Shared Broadcast Segments: Reconstructs pairwise mesh links for multi-endpoint networks with `shared_segment: True` metadata.
  - Dangling segments: Detected and flagged with informative warnings.
- **Coordinate Extraction**: Translates PNETLab `left` and `top` canvas positions into UNTM `DevicePosition(x, y)` to preserve original layout.
- **API Endpoint**:
  ```http
  POST /api/projects/{project_id}/uploads/{upload_id}/import?overwrite=true
  ```

### Example PNETLab Topology:
A ready-to-test `.unl` topology file is provided at `examples/enterprise_campus_lab.unl`.

---

## Network Topology Intelligence Engine (Task 05)

Network Auto-Configurator includes a deterministic, graph-based intelligence and diagnostic engine (`backend/app/topology/intelligence/`) powered by NetworkX.

### 1. Analysis Capabilities & Rule Categories
- **Device Connectivity (`rules/connectivity.py`)**:
  - `RULE_ISOLATED_DEVICE`: Detects completely isolated devices (degree 0).
  - `RULE_PARTITIONED_TOPOLOGY`: Detects fragmented network partitions.
  - `RULE_STUB_INFRASTRUCTURE_DEVICE`: Identifies routers or distribution switches with only a single uplink.
  - `RULE_UNUSUALLY_HIGH_FANOUT`: Detects over-subscribed aggregation nodes carrying > 70% of network links.
- **Redundancy & SPOF (`rules/redundancy.py`)**:
  - `RULE_SINGLE_POINT_OF_FAILURE`: Uses `networkx.articulation_points()` to find critical cut-vertices whose failure splits the network.
  - `RULE_CRITICAL_BRIDGE_LINK`: Uses `networkx.bridges()` to identify non-leaf links whose loss cuts inter-cluster transit.
  - `RULE_TRAFFIC_BOTTLENECK_NODE`: Evaluates betweenness centrality ($\ge 0.50$) to locate choke points.
- **Loops & Link Analysis (`rules/loops.py`)**:
  - `RULE_L2_SWITCHING_LOOP_RISK`: Identifies closed cycles among Layer 2 switches lacking LACP/STP evidence, warning of broadcast storm hazards.
  - `RULE_L3_ROUTED_MESH_CYCLE`: Distinguishes routed loops as beneficial dynamic multi-path redundancy (OSPF/BGP).
  - `RULE_UNBUNDLED_PARALLEL_LINKS`: Flags parallel physical links between the same pair of devices that lack LACP aggregation.
  - `RULE_SELF_CONNECTION`: Flags physical connections looping back to the same device.
- **Interfaces & Endpoints (`rules/interfaces.py`)**:
  - `RULE_INVALID_DEVICE_ENDPOINT`: Flags links referencing non-existent devices.
  - `RULE_MISSING_INTERFACE_ENDPOINT`: Flags links terminating on undeclared interface ports.
  - `RULE_DANGLING_UNRESOLVED_LINK`: Identifies links with unresolved interface endpoints.
  - `RULE_DUPLICATE_INTERFACE_ID`: Detects duplicate interface IDs on a single device.
  - `RULE_UNCONNECTED_INTERFACES`: Categorizes unused ports (differentiating switch spare capacity from router gaps).
- **Topology Design (`rules/design.py`)**:
  - `RULE_DIRECT_HOST_ROUTER_LINK`: Identifies workstations connected directly to core routers instead of access switches.
  - `RULE_UNKNOWN_DEVICE_ROLE`: Flags devices with unassigned roles.
  - `RULE_PERIMETER_FIREWALL_ABSENCE`: Notes lack of dedicated security appliances in multi-router networks.

### 2. Deterministic Health Score Formula (0 to 100)
- **Base Score**: 100
- **Deductions per Unique Finding**:
  - `Critical`: -25 points (Network partitions, SPOF on core routers, broken endpoints)
  - `High`: -15 points (L2 switching loops, SPOF on switches, non-redundant bridges, self-loops)
  - `Medium`: -8 points (Unbundled parallel links, stub routers, traffic bottlenecks)
  - `Low`: -3 points (High fan-out, direct host-to-router links, unclassified roles)
  - `Informational`: 0 points (Routed mesh cycles, spare switch ports, firewall advisory)
- **Edge Cases**:
  - Empty topology (0 devices): Score = 0 (`empty_topology`).
  - Single node (1 device): Score = 50 (`needs_review`).
- **Rating Tiers**:
  - 85–100: **Optimal** (Emerald)
  - 70–84: **Good** (Cyan)
  - 50–69: **Needs Review** (Amber)
  - 0–49: **Critical Risks** (Rose)

### 3. API Endpoints
- `POST /api/projects/{project_id}/analyze`: Analyzes the stored project topology.
- `POST /api/topology/analyze`: Analyzes an in-memory UNTM topology payload directly.

### 4. Interactive Frontend Highlighting
- Clicking any finding in the **Intelligence Drawer** highlights the affected devices and connections on the React Flow canvas with a cyan glow while dimming unaffected elements.
- "Clear Highlight" button returns the canvas to the complete view.

### 5. Known Limitations
- Analysis is graph-based and deterministic from topology metadata; it does not simulate live packet forwarding or dynamic protocol state.
- Scores evaluate topological resilience and structural hygiene; they do not guarantee hardware compliance or real-world link bandwidth.

---

## Cisco Packet Tracer 9.0.0 Local Bridge (Task 06)

NAC includes a modular local integration bridge for **Cisco Packet Tracer 9.0.0** (`bin/PacketTracer.exe`).

### 1. Architecture
- **Detector (`PacketTracerDetector`)**: Inspects Windows PE header, verifies 64-bit architecture, and safely extracts product version (`9.0.0.810`) via Windows `version.dll` ctypes.
- **Process Manager (`PacketTracerProcessManager`)**: Manages process lifecycle via detached process groups (`DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`), avoiding console hangs; tracks PIDs; monitors OS process lists; and tests TCP IPC socket readiness (port 39000).
- **Device Catalog (`PacketTracerDeviceCatalog`)**: Maps UNTM v1.1.0 device roles (`router`, `switch_l2`, `switch_l3`, `pc_host`, `server`, `firewall`, `cloud`) to verified Cisco Packet Tracer hardware models (e.g. Cisco 2911, Catalyst 2960-24TT, Catalyst 3560-24PS, PC-PT, Server-PT, ASA 5506-X).
- **Bridge Orchestrator (`PacketTracerBridge`)**: Unified service layer providing status, safe launch, termination, and catalog lookups.

### 2. API Endpoints
- `GET /api/packet-tracer/status`: Returns installation detection, version, architecture, running PIDs, and IPC socket listening status.
- `POST /api/packet-tracer/launch`: Safely launches Packet Tracer with structured options (`target_file`, `ipc_port`, `no_gui`, `timeout_seconds`).
- `POST /api/packet-tracer/terminate`: Safely terminates Packet Tracer processes.
- `GET /api/packet-tracer/catalog`: Returns verified hardware models and cable mappings.

---

## Verification & Testing

To verify the complete test suite:

```powershell
# Run all backend unit and integration tests (89 tests)
.\.venv\Scripts\pytest backend\tests

# Run frontend build & typecheck
cd frontend
npm run build
```




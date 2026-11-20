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

## Verification & Testing

To verify the complete test suite:

```powershell
# Run all backend unit and integration tests (56 tests)
.\.venv\Scripts\pytest backend\tests

# Run frontend build & typecheck
cd frontend
npm run build
```



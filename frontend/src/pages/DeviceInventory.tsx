import React, { useState, useEffect, useMemo } from 'react';
import {
  Server,
  Router,
  Cpu,
  Shield,
  Monitor,
  Search,
  Filter,
  RefreshCw,
  HardDrive,
  Layers,
  Cloud,
} from 'lucide-react';
import type { Project } from '../types/project';
import type { DeviceRole, UNTMDevice } from '../types/untm';
import { nacApi } from '../api/projects';

interface DeviceInventoryProps {
  currentProject: Project | null;
}

export const DeviceInventory: React.FC<DeviceInventoryProps> = ({ currentProject }) => {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<string>(currentProject?.id || 'all');
  const [searchQuery, setSearchQuery] = useState('');
  const [filterType, setFilterType] = useState<string>('all');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const fetchAll = async () => {
      try {
        setLoading(true);
        const list = await nacApi.getProjects();
        setProjects(list);
      } catch (err) {
        console.error('Failed to load projects for inventory:', err);
      } finally {
        setLoading(false);
      }
    };
    fetchAll();
  }, []);

  // Aggregate devices from projects
  const devices = useMemo(() => {
    const targetProjects =
      selectedProjectId === 'all'
        ? projects
        : projects.filter((p) => p.id === selectedProjectId);

    const list: Array<UNTMDevice & { projectName: string; projectId: string }> = [];

    for (const proj of targetProjects) {
      if (proj.topology_data?.devices) {
        for (const dev of proj.topology_data.devices) {
          list.push({
            ...dev,
            projectName: proj.name,
            projectId: proj.id,
          });
        }
      }
    }
    return list;
  }, [projects, selectedProjectId]);

  const filteredDevices = useMemo(() => {
    return devices.filter((dev) => {
      const devName = dev.hostname || dev.name || '';
      const devRole = dev.device_role || dev.device_type || 'unknown';

      const matchesSearch =
        devName.toLowerCase().includes(searchQuery.toLowerCase()) ||
        dev.id.toLowerCase().includes(searchQuery.toLowerCase()) ||
        dev.management_ip?.includes(searchQuery) ||
        dev.interfaces?.some((i) => (i.ipv4_address || i.ip_address)?.includes(searchQuery));

      const matchesType =
        filterType === 'all' ||
        devRole === filterType ||
        (filterType === 'switch' && (devRole === 'switch_l2' || devRole === 'switch_l3' || devRole === 'switch')) ||
        (filterType === 'host' && (devRole === 'pc_host' || devRole === 'host'));

      return matchesSearch && matchesType;
    });
  }, [devices, searchQuery, filterType]);

  const stats = useMemo(() => {
    return {
      total: devices.length,
      routers: devices.filter((d) => (d.device_role || d.device_type) === 'router').length,
      switches: devices.filter((d) => {
        const r = d.device_role || d.device_type;
        return r === 'switch_l2' || r === 'switch_l3' || r === 'switch';
      }).length,
      firewalls: devices.filter((d) => (d.device_role || d.device_type) === 'firewall').length,
      endpoints: devices.filter((d) => {
        const r = d.device_role || d.device_type;
        return r === 'pc_host' || r === 'host' || r === 'server';
      }).length,
    };
  }, [devices]);

  const getDeviceIcon = (role: DeviceRole) => {
    switch (role) {
      case 'router':
        return <Router className="w-4 h-4 text-emerald-400" />;
      case 'switch_l3':
        return <Layers className="w-4 h-4 text-blue-400" />;
      case 'switch_l2':
      case 'switch':
        return <Cpu className="w-4 h-4 text-cyan-400" />;
      case 'firewall':
        return <Shield className="w-4 h-4 text-rose-400" />;
      case 'pc_host':
      case 'host':
        return <Monitor className="w-4 h-4 text-amber-400" />;
      case 'server':
        return <Server className="w-4 h-4 text-indigo-400" />;
      case 'cloud':
        return <Cloud className="w-4 h-4 text-sky-400" />;
      default:
        return <HardDrive className="w-4 h-4 text-zinc-400" />;
    }
  };

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-6">
      {/* Title */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-[#202028]">
        <div>
          <div className="flex items-center gap-2 text-emerald-400 font-mono text-xs uppercase tracking-wider">
            <Server className="w-4 h-4" />
            <span>Universal Device Registry</span>
          </div>
          <h2 className="text-xl font-bold text-zinc-100 mt-1">Network Device Inventory</h2>
          <p className="text-xs text-zinc-400 mt-0.5">
            Normalized hardware inventory parsed across UNTM topologies.
          </p>
        </div>

        {/* Project Filter */}
        <div className="flex items-center gap-2">
          <span className="text-xs font-mono text-zinc-500">Scope:</span>
          <select
            value={selectedProjectId}
            onChange={(e) => setSelectedProjectId(e.target.value)}
            className="bg-[#121218] border border-[#23232c] text-xs font-mono text-zinc-200 rounded-lg px-3 py-1.5 outline-none focus:border-emerald-500/50"
          >
            <option value="all">All Projects ({projects.length})</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Mini Stats Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        <div className="bg-[#101015] border border-[#202028] rounded-lg p-3">
          <p className="text-[10px] font-mono text-zinc-500 uppercase">Total Devices</p>
          <p className="text-xl font-mono font-bold text-zinc-100 mt-1">{stats.total}</p>
        </div>
        <div className="bg-[#101015] border border-[#202028] rounded-lg p-3">
          <p className="text-[10px] font-mono text-zinc-500 uppercase">Routers</p>
          <p className="text-xl font-mono font-bold text-emerald-400 mt-1">{stats.routers}</p>
        </div>
        <div className="bg-[#101015] border border-[#202028] rounded-lg p-3">
          <p className="text-[10px] font-mono text-zinc-500 uppercase">Switches</p>
          <p className="text-xl font-mono font-bold text-cyan-400 mt-1">{stats.switches}</p>
        </div>
        <div className="bg-[#101015] border border-[#202028] rounded-lg p-3">
          <p className="text-[10px] font-mono text-zinc-500 uppercase">Firewalls</p>
          <p className="text-xl font-mono font-bold text-rose-400 mt-1">{stats.firewalls}</p>
        </div>
        <div className="bg-[#101015] border border-[#202028] rounded-lg p-3">
          <p className="text-[10px] font-mono text-zinc-500 uppercase">Endpoints</p>
          <p className="text-xl font-mono font-bold text-amber-400 mt-1">{stats.endpoints}</p>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-col sm:flex-row items-center gap-3">
        <div className="relative flex-1 w-full">
          <Search className="w-4 h-4 text-zinc-500 absolute left-3 top-2.5" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by device ID, hostname, IP address..."
            className="w-full bg-[#101015] border border-[#202028] rounded-lg pl-9 pr-3 py-2 text-xs font-mono text-zinc-200 placeholder:text-zinc-600 outline-none focus:border-emerald-500/50"
          />
        </div>

        <div className="flex items-center gap-2 w-full sm:w-auto">
          <Filter className="w-3.5 h-3.5 text-zinc-500" />
          <select
            value={filterType}
            onChange={(e) => setFilterType(e.target.value)}
            className="bg-[#101015] border border-[#202028] text-xs font-mono text-zinc-300 rounded-lg px-3 py-2 outline-none"
          >
            <option value="all">All Roles</option>
            <option value="router">Routers Only</option>
            <option value="switch">Switches (L2 & L3)</option>
            <option value="firewall">Firewalls Only</option>
            <option value="host">Hosts & PCs</option>
            <option value="server">Servers Only</option>
            <option value="cloud">Cloud Gateways</option>
          </select>
        </div>
      </div>

      {/* Inventory Table */}
      <div className="bg-[#101015] border border-[#202028] rounded-xl overflow-hidden shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-[#0b0b0e] border-b border-[#202028] text-zinc-400 uppercase text-[10px]">
              <tr>
                <th className="py-3 px-4">Device</th>
                <th className="py-3 px-4">Role</th>
                <th className="py-3 px-4">Hardware Model</th>
                <th className="py-3 px-4">Interfaces & IP Assignments</th>
                <th className="py-3 px-4">Project</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#181822]">
              {loading ? (
                <tr>
                  <td colSpan={5} className="py-12 text-center text-zinc-500">
                    <RefreshCw className="w-5 h-5 animate-spin mx-auto mb-2 text-zinc-400" />
                    Loading devices...
                  </td>
                </tr>
              ) : filteredDevices.length > 0 ? (
                filteredDevices.map((dev, idx) => {
                  const role = dev.device_role || dev.device_type || 'router';
                  const hostname = dev.hostname || dev.name || dev.id;
                  return (
                    <tr key={`${dev.projectId}-${dev.id}-${idx}`} className="hover:bg-[#14141b] transition-colors">
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-2.5">
                          <div className="p-1 rounded bg-[#181820] border border-[#242430]">
                            {getDeviceIcon(role)}
                          </div>
                          <div>
                            <p className="font-bold text-zinc-200">{hostname}</p>
                            <p className="text-[10px] text-zinc-500">ID: {dev.id}</p>
                          </div>
                        </div>
                      </td>

                      <td className="py-3 px-4">
                        <span className="capitalize text-zinc-300">
                          {role.replace('_', ' ')}
                        </span>
                      </td>

                      <td className="py-3 px-4 text-zinc-400">
                        {dev.model || 'Generic L3/L2 Platform'}
                      </td>

                      <td className="py-3 px-4">
                        {dev.interfaces && dev.interfaces.length > 0 ? (
                          <div className="space-y-1">
                            {dev.interfaces.map((intf) => {
                              const ip =
                                intf.ipv4_address
                                  ? `${intf.ipv4_address}${intf.ipv4_prefix_len !== undefined ? `/${intf.ipv4_prefix_len}` : ''}`
                                  : intf.ip_address || 'Unassigned';
                              return (
                                <div key={intf.id} className="text-[11px] flex items-center gap-2">
                                  <span className="text-zinc-500">{intf.name || intf.id}:</span>
                                  <span className="text-emerald-400">{ip}</span>
                                  {intf.vlan_id && (
                                    <span className="text-cyan-400 text-[10px]">VLAN {intf.vlan_id}</span>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        ) : (
                          <span className="text-zinc-600">None configured</span>
                        )}
                      </td>

                      <td className="py-3 px-4 text-zinc-400">
                        {dev.projectName}
                      </td>
                    </tr>
                  );
                })
              ) : (
                <tr>
                  <td colSpan={5} className="py-12 text-center text-zinc-500">
                    No devices match the selected filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

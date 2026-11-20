import { memo } from 'react';
import { Handle, Position } from '@xyflow/react';
import type { NodeProps } from '@xyflow/react';
import {
  Router,
  Server,
  HardDrive,
  Shield,
  Monitor,
  Cpu,
  Layers,
  Cloud,
} from 'lucide-react';
import type { DeviceRole } from '../../../types/untm';

export interface NetworkNodeData {
  label: string;
  hostname?: string;
  deviceRole?: DeviceRole;
  deviceType?: DeviceRole;
  model?: string;
  vendor?: string;
  managementIp?: string;
  ipAddress?: string;
  prefixLength?: number;
  interfaceCount?: number;
  status?: string;
  [key: string]: unknown;
}

const getDeviceIcon = (role: DeviceRole) => {
  switch (role) {
    case 'router':
      return <Router className="w-5 h-5 text-emerald-400" />;
    case 'switch_l3':
      return <Layers className="w-5 h-5 text-blue-400" />;
    case 'switch_l2':
    case 'switch':
      return <Cpu className="w-5 h-5 text-cyan-400" />;
    case 'firewall':
      return <Shield className="w-5 h-5 text-rose-400" />;
    case 'server':
      return <Server className="w-5 h-5 text-indigo-400" />;
    case 'pc_host':
    case 'host':
      return <Monitor className="w-5 h-5 text-amber-400" />;
    case 'cloud':
      return <Cloud className="w-5 h-5 text-sky-400" />;
    default:
      return <HardDrive className="w-5 h-5 text-zinc-400" />;
  }
};

const getRoleBadge = (role: DeviceRole) => {
  switch (role) {
    case 'router':
      return 'Router';
    case 'switch_l3':
      return 'L3 Switch';
    case 'switch_l2':
    case 'switch':
      return 'L2 Switch';
    case 'firewall':
      return 'Firewall';
    case 'server':
      return 'Server';
    case 'pc_host':
    case 'host':
      return 'PC / Host';
    case 'cloud':
      return 'Cloud';
    default:
      return 'Device';
  }
};

const getBadgeBorderColor = (role: DeviceRole, selected?: boolean) => {
  if (selected) return 'border-emerald-400 ring-2 ring-emerald-500/30';
  switch (role) {
    case 'router':
      return 'border-emerald-500/30 hover:border-emerald-500/60';
    case 'switch_l3':
      return 'border-blue-500/30 hover:border-blue-500/60';
    case 'switch_l2':
    case 'switch':
      return 'border-cyan-500/30 hover:border-cyan-500/60';
    case 'firewall':
      return 'border-rose-500/30 hover:border-rose-500/60';
    case 'server':
      return 'border-indigo-500/30 hover:border-indigo-500/60';
    case 'pc_host':
    case 'host':
      return 'border-amber-500/30 hover:border-amber-500/60';
    case 'cloud':
      return 'border-sky-500/30 hover:border-sky-500/60';
    default:
      return 'border-zinc-700 hover:border-zinc-500';
  }
};

export const NetworkNode = memo(({ data, selected }: NodeProps) => {
  const nodeData = data as unknown as NetworkNodeData;
  const role: DeviceRole = nodeData.deviceRole || nodeData.deviceType || 'router';
  const label = nodeData.hostname || nodeData.label || 'Node';
  const ip = nodeData.managementIp || nodeData.ipAddress;

  return (
    <div
      className={`relative min-w-[170px] bg-[#111116] border rounded-lg p-3 shadow-lg transition-all ${getBadgeBorderColor(
        role,
        selected
      )}`}
    >
      {/* 4 Handles for point-to-point network connections */}
      <Handle
        type="target"
        position={Position.Top}
        className="w-2.5 h-2.5 bg-zinc-400 border-2 border-[#111116] rounded-full"
      />
      <Handle
        type="source"
        position={Position.Bottom}
        className="w-2.5 h-2.5 bg-emerald-400 border-2 border-[#111116] rounded-full"
      />
      <Handle
        type="target"
        position={Position.Left}
        id="left"
        className="w-2.5 h-2.5 bg-zinc-400 border-2 border-[#111116] rounded-full"
      />
      <Handle
        type="source"
        position={Position.Right}
        id="right"
        className="w-2.5 h-2.5 bg-emerald-400 border-2 border-[#111116] rounded-full"
      />

      {/* Node Header */}
      <div className="flex items-center gap-2.5">
        <div className="p-1.5 rounded-md bg-[#181820] border border-[#23232c]">
          {getDeviceIcon(role)}
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-xs font-bold text-zinc-100 font-mono truncate">{label}</p>
          <div className="flex items-center gap-1.5 mt-0.5">
            <span className="text-[10px] text-zinc-400 uppercase font-mono tracking-wider">
              {getRoleBadge(role)}
            </span>
            {nodeData.model && (
              <span className="text-[9px] text-zinc-500 font-mono truncate">
                · {nodeData.model}
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Node Details (IP / Interfaces) */}
      {ip && (
        <div className="mt-2 pt-2 border-t border-[#1e1e26] flex items-center justify-between text-[10px] font-mono">
          <span className="text-zinc-500">{nodeData.managementIp ? 'MGMT' : 'IP'}</span>
          <span className="text-emerald-400 font-medium truncate max-w-[110px]">{ip}</span>
        </div>
      )}

      {nodeData.interfaceCount !== undefined && nodeData.interfaceCount > 0 && (
        <div className="mt-1 flex items-center justify-between text-[9px] font-mono text-zinc-500">
          <span>Ports</span>
          <span>{nodeData.interfaceCount} configured</span>
        </div>
      )}
    </div>
  );
});

NetworkNode.displayName = 'NetworkNode';

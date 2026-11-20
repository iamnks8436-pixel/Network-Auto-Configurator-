/**
 * API client for Cisco Packet Tracer 9.0.0 Bridge
 */
import { apiFetch } from './client';
import type {
  PacketTracerStatusResponse,
  PacketTracerLaunchRequest,
  PacketTracerLaunchResponse,
  PacketTracerTerminateRequest,
  PacketTracerTerminateResponse,
  PacketTracerCatalogResponse,
} from '../types/packet_tracer';

const BASE_PREFIX = '/api/packet-tracer';

export const getPacketTracerStatus = async (): Promise<PacketTracerStatusResponse> => {
  return apiFetch<PacketTracerStatusResponse>(`${BASE_PREFIX}/status`);
};

export const launchPacketTracer = async (
  req: PacketTracerLaunchRequest = {}
): Promise<PacketTracerLaunchResponse> => {
  return apiFetch<PacketTracerLaunchResponse>(`${BASE_PREFIX}/launch`, {
    method: 'POST',
    body: JSON.stringify(req),
  });
};

export const terminatePacketTracer = async (
  req: PacketTracerTerminateRequest = {}
): Promise<PacketTracerTerminateResponse> => {
  return apiFetch<PacketTracerTerminateResponse>(`${BASE_PREFIX}/terminate`, {
    method: 'POST',
    body: JSON.stringify(req),
  });
};

export const getPacketTracerCatalog = async (): Promise<PacketTracerCatalogResponse> => {
  return apiFetch<PacketTracerCatalogResponse>(`${BASE_PREFIX}/catalog`);
};

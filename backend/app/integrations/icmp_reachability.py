"""Bounded ICMP echo to one enrolled address. No raw socket, scan or shell.

Uses Linux unprivileged ICMP sockets, which only send echo requests; the host
must permit the worker's group in net.ipv4.ping_group_range.
"""
import ipaddress
import os
import socket
import statistics
import struct
import time
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.integrations.read_only import IntegrationFailure


class ReachabilityConfig(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, hide_input_in_errors=True, allow_inf_nan=False)
    enabled: bool = False
    admin_approved: bool = False
    device_id: int = Field(ge=1, strict=True)
    address: str
    allowed_addresses: tuple[str, ...] = Field(min_length=1, max_length=8)
    count: int = Field(5, ge=3, le=10)
    spacing_seconds: float = Field(.2, ge=.2, le=1)
    timeout_seconds: float = Field(1, ge=.2, le=2)
    min_interval_seconds: int = Field(60, ge=30, le=86400)

    def validate_connection(self):
        if not self.enabled or not self.admin_approved:
            raise IntegrationFailure('disabled')
        try:
            address = ipaddress.ip_address(self.address)
            if (address.version != 4 or address not in {ipaddress.ip_address(a) for a in self.allowed_addresses}
                    or address.is_multicast or address.is_unspecified or address.is_loopback
                    or address.is_link_local or int(address) == 0xffffffff):
                raise ValueError()
        except ValueError:
            raise IntegrationFailure('endpoint_denied') from None
        return str(address)


class ReachabilitySnapshot(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    schema_version: Literal['reachability_v1'] = 'reachability_v1'
    method: Literal['icmp_echo'] = 'icmp_echo'
    sent: int = Field(ge=3, le=10)
    received: int = Field(ge=0, le=10)
    loss_percent: float = Field(ge=0, le=100)
    latency_min_ms: float | None = Field(None, ge=0, le=60000)
    latency_avg_ms: float | None = Field(None, ge=0, le=60000)
    latency_max_ms: float | None = Field(None, ge=0, le=60000)
    jitter_ms: float | None = Field(None, ge=0, le=60000)

    @model_validator(mode='after')
    def measured(self):
        if self.received > self.sent or abs(self.loss_percent - (1 - self.received / self.sent) * 100) > .01:
            raise ValueError('Loss must be measured from the sent and received echoes')
        if (self.received == 0) != (self.latency_avg_ms is None):
            raise ValueError('Latency exists only for received echoes')
        return self


def snapshot(sent, times):
    return ReachabilitySnapshot(
        sent=sent, received=len(times), loss_percent=(1 - len(times) / sent) * 100,
        latency_min_ms=min(times, default=None), latency_max_ms=max(times, default=None),
        latency_avg_ms=statistics.fmean(times) if times else None,
        jitter_ms=statistics.fmean(abs(a - b) for a, b in zip(times, times[1:])) if len(times) > 1 else None)


def checksum(data):
    total = sum(struct.unpack(f'!{len(data) // 2}H', data))
    total = (total >> 16) + (total & 0xffff)
    return ~(total + (total >> 16)) & 0xffff


def echo(sock, address, sequence, timeout, token):
    body = token + struct.pack('!Q', sequence)
    header = struct.pack('!BBHHH', 8, 0, 0, 0, sequence)
    packet = struct.pack('!BBHHH', 8, 0, checksum(header + body), 0, sequence) + body
    started = time.perf_counter()
    try:
        sock.sendto(packet, (address, 0))
    except OSError:
        # Nothing left this host: a missing route or local filter says nothing
        # about the device.
        raise IntegrationFailure('unavailable') from None
    try:
        while (left := timeout - (time.perf_counter() - started)) > 0:
            sock.settimeout(left)
            data, source = sock.recvfrom(256)
            # The kernel demultiplexes by socket; still require our own token.
            if source[0] == address and len(data) >= 8 and data[0] == 0 and data[8:] == body:
                return (time.perf_counter() - started) * 1000
    except OSError:
        pass  # Timeout or an ICMP error: a lost echo, not proof of its cause.
    return None


def collect(config, *, open_socket=None, sleep=time.sleep):
    from app.services.integration_interlock import disabled
    from app.core_readonly_worker import transport_guard
    address = config.validate_connection()
    if disabled():
        raise IntegrationFailure('disabled')
    transport_guard()
    try:
        sock = (open_socket or (lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_ICMP)))()
    except OSError:
        # Missing host permission is a collector fault, never an unreachable device.
        raise IntegrationFailure('unsupported') from None
    times, token = [], os.urandom(16)
    with sock:
        for sequence in range(1, config.count + 1):
            if disabled():
                raise IntegrationFailure('disabled')
            if sequence > 1:
                sleep(config.spacing_seconds)
            measured = echo(sock, address, sequence, config.timeout_seconds, token)
            if measured is not None:
                times.append(measured)
    return snapshot(config.count, times)

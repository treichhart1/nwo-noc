"""Standard-MIB read-only GETs for explicitly enrolled objects.

IF-MIB (RFC 2863), HOST-RESOURCES-MIB (RFC 2790), UPS-MIB (RFC 1628),
ENTITY-SENSOR-MIB (RFC 3433), BGP4-MIB (RFC 4273) and OSPF-MIB (RFC 4750).

Every OID is built here from an enrolled index; configuration cannot supply an
OID. There is no walk, bulk read, discovery, SET, trap or credential guessing.
UPS test and shutdown/reboot/startup control objects are deliberately absent.
"""
import asyncio
import hashlib
import ipaddress
import time
from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
from app.integrations.read_only import IntegrationFailure
from app.integrations.radio_snmp import PysnmpGET, SNMPCredentials

SYS_UPTIME = '1.3.6.1.2.1.1.3.0'
IF = '1.3.6.1.2.1.2.2.1.'
IFX = '1.3.6.1.2.1.31.1.1.1.'
INTERFACE = {
    'type': IF + '3', 'speed': IF + '5', 'admin': IF + '7', 'oper': IF + '8', 'last_change': IF + '9',
    'rx_octets_32': IF + '10', 'rx_packets_32': IF + '11', 'rx_discards': IF + '13', 'rx_errors': IF + '14',
    'tx_octets_32': IF + '16', 'tx_packets_32': IF + '17', 'tx_discards': IF + '19', 'tx_errors': IF + '20',
    'rx_octets_64': IFX + '6', 'rx_packets_64': IFX + '7', 'tx_octets_64': IFX + '10', 'tx_packets_64': IFX + '11',
    'high_speed': IFX + '15', 'discontinuity': IFX + '19',
}
IDENTITY = {'ifName': IFX + '1', 'ifDescr': IF + '2'}
OPER = {1: 'up', 2: 'down', 3: 'testing', 4: 'unknown', 5: 'dormant', 6: 'not_present', 7: 'lower_layer_down'}
ADMIN = {1: 'up', 2: 'down', 3: 'testing'}
CPU = '1.3.6.1.2.1.25.3.3.1.2.'
STORAGE = {'units': '1.3.6.1.2.1.25.2.3.1.4.', 'size': '1.3.6.1.2.1.25.2.3.1.5.', 'used': '1.3.6.1.2.1.25.2.3.1.6.'}
UPS = '1.3.6.1.2.1.33.1.'
UPS_SCALARS = {
    'battery_status': UPS + '2.1.0', 'seconds_on_battery': UPS + '2.2.0', 'runtime_minutes': UPS + '2.3.0',
    'charge_percent': UPS + '2.4.0', 'battery_decivolts': UPS + '2.5.0', 'battery_temperature': UPS + '2.7.0',
    'input_line_bads': UPS + '3.1.0', 'output_source': UPS + '4.1.0', 'alarms_present': UPS + '6.1.0',
}
UPS_INPUT_VOLTAGE = UPS + '3.3.1.3.'
UPS_OUTPUT = {'voltage': UPS + '4.4.1.2.', 'watts': UPS + '4.4.1.4.', 'load': UPS + '4.4.1.5.'}
BATTERY = {1: 'unknown', 2: 'normal', 3: 'low', 4: 'depleted'}
SOURCE = {1: 'other', 2: 'none', 3: 'normal', 4: 'bypass', 5: 'battery', 6: 'booster', 7: 'reducer'}
SENSOR = '1.3.6.1.2.1.99.1.1.1.'
SENSOR_TYPES = {3: 'volts_ac', 4: 'volts_dc', 8: 'celsius', 9: 'percent_rh', 12: 'truth_value'}
SCALE = {i: e for i, e in zip(range(1, 18), (-24, -21, -18, -15, -12, -9, -6, -3, 0, 3, 6, 9, 12, 18, 15, 21, 24))}
ROLES = {
    'cabinet_temperature': ('celsius', -100, 200), 'equipment_temperature': ('celsius', -100, 200),
    'humidity': ('percent_rh', 0, 100), 'dc_voltage': ('volts_dc', 0, 1000), 'battery_voltage': ('volts_dc', 0, 1000),
    'ac_present': ('truth_value', 0, 1), 'supply_ok': ('truth_value', 0, 1), 'door_open': ('truth_value', 0, 1),
}
BGP = '1.3.6.1.2.1.15.3.1.'
BGP_STATES = {1: 'idle', 2: 'connect', 3: 'active', 4: 'opensent', 5: 'openconfirm', 6: 'established'}
OSPF = '1.3.6.1.2.1.14.10.1.'
OSPF_STATES = {1: 'down', 2: 'attempt', 3: 'init', 4: '2-way', 5: 'exstart', 6: 'exchange', 7: 'loading', 8: 'full'}
ABSENT = 'absent'
INDEX = Field(ge=1, le=2147483647, strict=True)


class Closed(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, hide_input_in_errors=True, allow_inf_nan=False)


def peer_address(value):
    address = ipaddress.ip_address(value)
    if address.version != 4 or str(address) != value or address.is_multicast or address.is_unspecified or address.is_loopback:
        raise ValueError('Exact IPv4 neighbor address required')
    return value


class InterfaceTarget(Closed):
    index: int = INDEX
    identity: Literal['ifName', 'ifDescr'] = 'ifName'
    name: str = Field(min_length=1, max_length=120)


class StorageTarget(Closed):
    index: int = INDEX


class UPSTarget(Closed):
    input_lines: int = Field(1, ge=0, le=3)
    output_lines: int = Field(1, ge=0, le=3)
    # Utility presence is asserted only between two operator-reviewed voltages.
    input_present_volts: float | None = Field(None, gt=0, le=1000)
    input_absent_volts: float | None = Field(None, ge=0, le=1000)

    @model_validator(mode='after')
    def ordered(self):
        given = [v for v in (self.input_present_volts, self.input_absent_volts) if v is not None]
        if len(given) == 1 or len(given) == 2 and self.input_absent_volts >= self.input_present_volts:
            raise ValueError('Both input voltage thresholds are required, absent below present')
        return self


class SensorTarget(Closed):
    index: int = INDEX
    role: Literal['cabinet_temperature', 'equipment_temperature', 'humidity', 'dc_voltage', 'battery_voltage',
                  'ac_present', 'supply_ok', 'door_open']
    label: str = Field(min_length=1, max_length=80)
    # Contact wiring differs by installation: polarity is never assumed.
    true_means_role: bool | None = None

    @model_validator(mode='after')
    def polarity(self):
        if (ROLES[self.role][0] == 'truth_value') != (self.true_means_role is not None):
            raise ValueError('Contact sensors require a reviewed polarity; measurements must not declare one')
        return self


class OSPFTarget(Closed):
    address: str
    interface_index: int = Field(0, ge=0, le=2147483647, strict=True)


class V2cAuthorization(Closed):
    """A separate, expiring decision for one device that cannot use SNMPv3."""
    device_id: int = Field(ge=1, strict=True)
    address: str
    reference: str = Field(pattern=r'^[A-Za-z0-9_.:/ -]{3,160}$')
    reason: Literal['equipment_cannot_support_snmpv3']
    acknowledged_cleartext: Literal[True]
    expires_at: datetime


class V2cCredentials(Closed):
    community: SecretStr = Field(repr=False)

    @model_validator(mode='after')
    def bounded(self):
        value = self.community.get_secret_value()
        if not 8 <= len(value) <= 64 or any(not 33 <= ord(c) <= 126 for c in value) or value.casefold() in {
                'public', 'private', 'community', 'password', 'readonly', 'snmpread', 'cambium', 'ubiquiti'}:
            raise ValueError('Unique read-only community required')
        return self


class StandardConfig(Closed):
    enabled: bool = False
    admin_approved: bool = False
    device_id: int = Field(ge=1, strict=True)
    address: str
    allowed_addresses: tuple[str, ...] = Field(min_length=1, max_length=8)
    version: Literal['v3', 'v2c'] = 'v3'
    legacy_v2c: V2cAuthorization | None = None
    credentials_file: str = Field(repr=False, exclude=True)
    profile: str = Field(pattern=r'^[a-z0-9][a-z0-9.-]{2,63}$')
    model: str = Field(min_length=1, max_length=80)
    firmware: str = Field(min_length=1, max_length=80)
    timeout_seconds: float = Field(2, ge=.2, le=3)
    retries: int = Field(1, ge=0, le=2)
    min_interval_seconds: int = Field(60, ge=60, le=86400)
    interfaces: tuple[InterfaceTarget, ...] = Field((), max_length=32)
    processors: tuple[int, ...] = Field((), max_length=16)
    memory: StorageTarget | None = None
    ups: UPSTarget | None = None
    sensors: tuple[SensorTarget, ...] = Field((), max_length=16)
    bgp_peers: tuple[str, ...] = Field((), max_length=8)
    ospf_neighbors: tuple[OSPFTarget, ...] = Field((), max_length=7)

    @model_validator(mode='after')
    def exact(self):
        groups = [[t.index for t in self.interfaces], [t.name for t in self.interfaces], list(self.processors),
                  [t.index for t in self.sensors], list(self.bgp_peers),
                  [(t.address, t.interface_index) for t in self.ospf_neighbors]]
        if any(len(g) != len(set(g)) for g in groups):
            raise ValueError('Enrolled objects must be unique')
        if any(type(i) is not int or not 1 <= i <= 2147483647 for i in self.processors):
            raise ValueError('Exact processor indexes required')
        for value in (*self.bgp_peers, *(t.address for t in self.ospf_neighbors)):
            peer_address(value)
        roles = [s.role for s in self.sensors]
        if len(roles) != len(set(roles)):
            raise ValueError('One enrolled sensor per role; enroll further sensors on their own device')
        if not (any(groups) or self.memory or self.ups):
            raise ValueError('At least one explicit object required')
        if (self.version == 'v2c') != (self.legacy_v2c is not None):
            raise ValueError('SNMPv2c needs its own authorization, and only SNMPv2c may carry one')
        return self

    def validate_connection(self, now=None):
        if not self.enabled or not self.admin_approved:
            raise IntegrationFailure('disabled')
        try:
            address = ipaddress.ip_address(self.address)
            allowed = {ipaddress.ip_address(a) for a in self.allowed_addresses}
            if (address.version != 4 or address not in allowed or address.is_multicast or address.is_unspecified
                    or address.is_loopback or address.is_link_local or int(address) == 0xffffffff
                    or not self.credentials_file.startswith('/')):
                raise ValueError()
        except ValueError:
            raise IntegrationFailure('endpoint_denied') from None
        if self.version == 'v2c':
            from app.core.config import settings
            grant = self.legacy_v2c
            if not settings.snmp_legacy_v2c_enabled or not settings.snmp_legacy_v2c_approved:
                raise IntegrationFailure('disabled')
            if (grant.device_id != self.device_id or grant.address != self.address or grant.expires_at.tzinfo is None
                    or grant.expires_at <= (now or datetime.now(timezone.utc))):
                raise IntegrationFailure('operation_denied')
        return str(address)


def credentials(config, vault_key_file):
    """Decrypt one device's credentials; plain-text files are refused."""
    import json
    from app.notifications.secrets import unseal
    from app.radio_poll import private_json
    sealed = private_json(config.credentials_file, max_bytes=8192)
    if not isinstance(sealed, dict) or set(sealed) != {'sealed'} or not isinstance(sealed['sealed'], str):
        raise IntegrationFailure('configuration_invalid')
    model = SNMPCredentials if config.version == 'v3' else V2cCredentials
    try:
        return model.model_validate(json.loads(unseal(vault_key_file, sealed['sealed'])))
    except (ValueError, OSError):
        raise IntegrationFailure('configuration_invalid') from None


class StandardGET(PysnmpGET):
    """The credential type selects the version; nothing here can downgrade."""
    def security(self, credentials):
        if isinstance(credentials, V2cCredentials):
            from pysnmp.hlapi.v3arch.asyncio import CommunityData
            return CommunityData('nwo-noc', credentials.community.get_secret_value(), mpModel=1)
        return super().security(credentials)


class InterfaceReading(Closed):
    index: int = Field(ge=1, le=2147483647)
    label: str = Field(max_length=120)
    identity: str = Field(pattern=r'^[a-f0-9]{16}$')
    state: Literal['ok', 'absent', 'identity_changed']
    uptime_ticks: int | None = Field(None, ge=0, le=2**32 - 1)
    type: int | None = Field(None, ge=0, le=65535)
    admin: Literal['up', 'down', 'testing'] | None = None
    oper: Literal['up', 'down', 'testing', 'unknown', 'dormant', 'not_present', 'lower_layer_down'] | None = None
    last_change_ticks: int | None = Field(None, ge=0, le=2**32 - 1)
    discontinuity_ticks: int | None = Field(None, ge=0, le=2**32 - 1)
    speed_bps: int | None = Field(None, ge=0, le=10**15)
    counter_bits: Literal[32, 64] | None = None
    packet_bits: Literal[32, 64] | None = None
    rx_octets: int | None = Field(None, ge=0, le=2**64 - 1)
    tx_octets: int | None = Field(None, ge=0, le=2**64 - 1)
    rx_packets: int | None = Field(None, ge=0, le=2**64 - 1)
    tx_packets: int | None = Field(None, ge=0, le=2**64 - 1)
    rx_errors: int | None = Field(None, ge=0, le=2**32 - 1)
    tx_errors: int | None = Field(None, ge=0, le=2**32 - 1)
    rx_discards: int | None = Field(None, ge=0, le=2**32 - 1)
    tx_discards: int | None = Field(None, ge=0, le=2**32 - 1)


class UPSReading(Closed):
    battery_status: Literal['unknown', 'normal', 'low', 'depleted'] | None = None
    output_source: Literal['other', 'none', 'normal', 'bypass', 'battery', 'booster', 'reducer'] | None = None
    seconds_on_battery: int | None = Field(None, ge=0, le=2**31 - 1)
    runtime_minutes: int | None = Field(None, ge=0, le=1000000)
    charge_percent: int | None = Field(None, ge=0, le=100)
    battery_voltage: float | None = Field(None, ge=0, le=1000)
    battery_temperature_c: int | None = Field(None, ge=-100, le=200)
    input_line_bads: int | None = Field(None, ge=0, le=2**32 - 1)
    alarms_present: int | None = Field(None, ge=0, le=10000)
    input_voltage: float | None = Field(None, ge=0, le=1000)
    output_voltage: float | None = Field(None, ge=0, le=1000)
    output_watts: float | None = Field(None, ge=0, le=1e7)
    load_percent: int | None = Field(None, ge=0, le=200)
    ac_present: bool | None = None


class SensorReading(Closed):
    index: int = Field(ge=1, le=2147483647)
    role: Literal['cabinet_temperature', 'equipment_temperature', 'humidity', 'dc_voltage', 'battery_voltage',
                  'ac_present', 'supply_ok', 'door_open']
    label: str = Field(max_length=80)
    state: Literal['ok', 'absent', 'unavailable', 'nonoperational', 'unit_mismatch', 'invalid']
    value: float | bool | None = None


class RoutingReading(Closed):
    protocol: Literal['bgp', 'ospf']
    peer: str = Field(max_length=64)
    state: str = Field(pattern=r'^[a-z0-9-]{1,20}$')
    status: Literal['up', 'down'] | None = None
    remote_as: int | None = Field(None, ge=0, le=2**32 - 1)
    transitions: int | None = Field(None, ge=0, le=2**32 - 1)
    established_seconds: int | None = Field(None, ge=0, le=2**32 - 1)


class StandardSnapshot(Closed):
    schema_version: Literal['standard_snmp_v1'] = 'standard_snmp_v1'
    profile: str = Field(max_length=64)
    model: str = Field(max_length=80)
    firmware: str = Field(max_length=80)
    security: Literal['snmpv3_authpriv', 'snmpv2c_legacy_cleartext']
    uptime_ticks: int = Field(ge=0, le=2**32 - 1)
    cpu_percent: float | None = Field(None, ge=0, le=100)
    ram_percent: float | None = Field(None, ge=0, le=100)
    interfaces: tuple[InterfaceReading, ...] = Field((), max_length=32)
    ups: UPSReading | None = None
    sensors: tuple[SensorReading, ...] = Field((), max_length=16)
    routing: tuple[RoutingReading, ...] = Field((), max_length=15)


def integer(value, low=0, high=2**64 - 1):
    return value if type(value) is int and low <= value <= high else None


def bgp_status(state):
    return 'up' if state == 'established' else 'down' if state in BGP_STATES.values() or state == ABSENT else None


def ospf_status(state):
    # 2-Way is the normal resting state between two non-designated routers.
    return 'up' if state in {'full', '2-way'} else 'down' if state in {'down', 'attempt', 'init', ABSENT} else None


def requests(config):
    """One PDU per object, so its counters and sysUpTime are read together."""
    out = []
    for t in config.interfaces:
        out.append([SYS_UPTIME, IDENTITY[t.identity] + f'.{t.index}'] + [f'{oid}.{t.index}' for oid in INTERFACE.values()])
    if config.processors or config.memory:
        oids = [SYS_UPTIME] + [CPU + str(i) for i in config.processors]
        if config.memory:
            oids += [oid + str(config.memory.index) for oid in STORAGE.values()]
        out.append(oids)
    if config.ups:
        out.append([SYS_UPTIME, *UPS_SCALARS.values()]
                   + [UPS_INPUT_VOLTAGE + str(i + 1) for i in range(config.ups.input_lines)]
                   + [oid + str(i + 1) for i in range(config.ups.output_lines) for oid in UPS_OUTPUT.values()])
    for chunk in range(0, len(config.sensors), 4):
        out.append([SYS_UPTIME] + [f'{SENSOR}{column}.{s.index}' for s in config.sensors[chunk:chunk + 4] for column in range(1, 6)])
    if config.bgp_peers:
        out.append([SYS_UPTIME] + [f'{BGP}{column}.{p}' for p in config.bgp_peers for column in (2, 9, 15, 16)])
    if config.ospf_neighbors:
        out.append([SYS_UPTIME] + [f'{OSPF}{column}.{t.address}.{t.interface_index}' for t in config.ospf_neighbors for column in (6, 7)])
    return out


def identity_oids(config):
    return tuple(IDENTITY[t.identity] + f'.{t.index}' for t in config.interfaces)


def interface_reading(target, values):
    expected = hashlib.sha256(target.name.encode()).hexdigest()
    seen = values.get(f'{IDENTITY[target.identity]}.{target.index}')
    base = {'index': target.index, 'label': target.name, 'identity': expected[:16]}
    uptime = integer(values.get(SYS_UPTIME), high=2**32 - 1)
    if not isinstance(seen, str) or seen == 'unsupported':
        return InterfaceReading(**base, state='absent', uptime_ticks=uptime)
    if seen != expected:
        return InterfaceReading(**base, state='identity_changed', uptime_ticks=uptime)
    v = {k: values.get(f'{oid}.{target.index}') for k, oid in INTERFACE.items()}
    wide = {k: integer(v[k]) for k in ('rx_octets_64', 'tx_octets_64', 'rx_packets_64', 'tx_packets_64')}
    narrow = {k: integer(v[k], high=2**32 - 1) for k in ('rx_octets_32', 'tx_octets_32', 'rx_packets_32', 'tx_packets_32')}

    def pair(name):
        if wide[f'rx_{name}_64'] is not None and wide[f'tx_{name}_64'] is not None:
            return 64, wide[f'rx_{name}_64'], wide[f'tx_{name}_64']
        if narrow[f'rx_{name}_32'] is not None or narrow[f'tx_{name}_32'] is not None:
            return 32, narrow[f'rx_{name}_32'], narrow[f'tx_{name}_32']
        return None, None, None

    bits, rx, tx = pair('octets')
    packet_bits, rx_packets, tx_packets = pair('packets')
    high, speed = integer(v['high_speed'], high=10**9), integer(v['speed'], high=2**32 - 1)
    # ifSpeed saturates at 2^32-1; ifHighSpeed is zero for links below 1 Mb/s.
    speed_bps = high * 1000000 if high else speed if speed and speed < 2**32 - 1 else None
    return InterfaceReading(
        **base, state='ok', uptime_ticks=uptime, type=integer(v['type'], high=65535),
        admin=ADMIN.get(v['admin']), oper=OPER.get(v['oper']),
        last_change_ticks=integer(v['last_change'], high=2**32 - 1),
        discontinuity_ticks=integer(v['discontinuity'], high=2**32 - 1),
        speed_bps=speed_bps, counter_bits=bits, packet_bits=packet_bits, rx_octets=rx, tx_octets=tx,
        rx_packets=rx_packets, tx_packets=tx_packets,
        **{k: integer(v[k], high=2**32 - 1) for k in ('rx_errors', 'tx_errors', 'rx_discards', 'tx_discards')})


def ups_reading(target, values):
    v = {k: values.get(oid) for k, oid in UPS_SCALARS.items()}
    inputs = [integer(values.get(UPS_INPUT_VOLTAGE + str(i + 1)), high=1000) for i in range(target.input_lines)]
    out = {k: [integer(values.get(oid + str(i + 1)), high={'voltage': 1000, 'watts': 10**7, 'load': 200}[k])
               for i in range(target.output_lines)] for k, oid in UPS_OUTPUT.items()}

    def complete(items, fn):
        return fn(items) if items and all(i is not None for i in items) else None

    lowest = complete(inputs, min)
    present = None
    if target.input_present_volts is not None and lowest is not None:
        # A partial three-phase loss is not "present"; between thresholds is unknown.
        present = True if lowest >= target.input_present_volts else (
            False if max(inputs) <= target.input_absent_volts else None)
    decivolts = integer(v['battery_decivolts'], high=10000)
    return UPSReading(
        battery_status=BATTERY.get(v['battery_status']), output_source=SOURCE.get(v['output_source']),
        seconds_on_battery=integer(v['seconds_on_battery'], high=2**31 - 1),
        runtime_minutes=integer(v['runtime_minutes'], high=1000000), charge_percent=integer(v['charge_percent'], high=100),
        battery_voltage=decivolts / 10 if decivolts is not None else None,
        battery_temperature_c=integer(v['battery_temperature'], -100, 200),
        input_line_bads=integer(v['input_line_bads'], high=2**32 - 1), alarms_present=integer(v['alarms_present'], high=10000),
        input_voltage=lowest, output_voltage=complete(out['voltage'], min), output_watts=complete(out['watts'], sum),
        load_percent=complete(out['load'], max), ac_present=present)


def sensor_reading(target, values):
    kind, scale, precision, value, status = (values.get(f'{SENSOR}{c}.{target.index}') for c in range(1, 6))
    base = {'index': target.index, 'role': target.role, 'label': target.label}
    if any(x == 'unsupported' for x in (kind, value)):
        return SensorReading(**base, state='absent')
    if status != 1:
        return SensorReading(**base, state={2: 'unavailable', 3: 'nonoperational'}.get(status, 'invalid'))
    unit, low, high = ROLES[target.role]
    if SENSOR_TYPES.get(kind) != unit:
        return SensorReading(**base, state='unit_mismatch')
    if unit == 'truth_value':
        # SNMP TruthValue: true(1), false(2).
        if value not in (1, 2) or type(value) is not int:
            return SensorReading(**base, state='invalid')
        return SensorReading(**base, state='ok', value=(value == 1) == target.true_means_role)
    if type(value) is not int or not -10**9 < value < 10**9 or scale not in SCALE or type(precision) is not int or not -8 <= precision <= 9:
        return SensorReading(**base, state='invalid')
    # RFC 3433: positive precision is a count of decimal places; negative values
    # only describe significant digits and do not move the decimal point.
    number = round(value * 10.0 ** (SCALE[scale] - max(0, precision)), 9)
    if not low <= number <= high:
        return SensorReading(**base, state='invalid')
    return SensorReading(**base, state='ok', value=number)


def routing_readings(config, values):
    out = []
    for peer in config.bgp_peers:
        raw = {c: values.get(f'{BGP}{c}.{peer}') for c in (2, 9, 15, 16)}
        if raw[2] == 'unsupported':
            out.append(RoutingReading(protocol='bgp', peer=peer, state=ABSENT, status=bgp_status(ABSENT)))
            continue
        state = BGP_STATES.get(raw[2], 'unknown')
        out.append(RoutingReading(protocol='bgp', peer=peer, state=state, status=bgp_status(state),
            remote_as=integer(raw[9], high=2**32 - 1), transitions=integer(raw[15], high=2**32 - 1),
            established_seconds=integer(raw[16], high=2**32 - 1) if state == 'established' else None))
    for t in config.ospf_neighbors:
        raw = values.get(f'{OSPF}6.{t.address}.{t.interface_index}')
        state = ABSENT if raw == 'unsupported' else OSPF_STATES.get(raw, 'unknown')
        out.append(RoutingReading(protocol='ospf', peer=t.address, state=state, status=ospf_status(state),
            transitions=integer(values.get(f'{OSPF}7.{t.address}.{t.interface_index}'), high=2**32 - 1)))
    return out


def normalize(config, answers):
    """answers: one {oid: value} mapping per request, in request order."""
    try:
        answers = list(answers)
        pending = iter(answers)
        uptimes = [integer(a.get(SYS_UPTIME), high=2**32 - 1) for a in answers]
        if any(u is None for u in uptimes):
            raise ValueError('Every response must carry sysUpTime')
        fields = {'interfaces': tuple(interface_reading(t, next(pending)) for t in config.interfaces)}
        if config.processors or config.memory:
            values = next(pending)
            loads = [integer(values.get(CPU + str(i)), high=100) for i in config.processors]
            if loads and all(v is not None for v in loads):
                fields['cpu_percent'] = round(sum(loads) / len(loads), 2)
            if config.memory:
                size, used = (integer(values.get(STORAGE[k] + str(config.memory.index)), 0, 2**31 - 1) for k in ('size', 'used'))
                if size and used is not None and used <= size:
                    fields['ram_percent'] = round(used / size * 100, 2)
        if config.ups:
            fields['ups'] = ups_reading(config.ups, next(pending))
        sensors = {}
        for _ in range(0, len(config.sensors), 4):
            sensors.update(next(pending))
        fields['sensors'] = tuple(sensor_reading(t, sensors) for t in config.sensors)
        routing = {}
        for group in (config.bgp_peers, config.ospf_neighbors):
            if group:
                routing.update(next(pending))
        fields['routing'] = tuple(routing_readings(config, routing))
        return StandardSnapshot(profile=config.profile, model=config.model, firmware=config.firmware,
            security='snmpv3_authpriv' if config.version == 'v3' else 'snmpv2c_legacy_cleartext',
            uptime_ticks=uptimes[0], **fields)
    except (ValueError, TypeError, AttributeError, StopIteration):
        raise IntegrationFailure('invalid_response') from None


class StandardCollector:
    def __init__(self, config, *, transport=None, clock=time.monotonic, sleep=asyncio.sleep):
        self.config, self.clock, self.sleep = config, clock, sleep
        self.transport = transport or StandardGET(digest_oids=identity_oids(config))

    async def one(self, address, credentials, oids):
        from app.services.integration_interlock import disabled
        from app.core_readonly_worker import transport_guard
        for attempt in range(self.config.retries + 1):
            if disabled():
                raise IntegrationFailure('disabled')
            transport_guard()
            try:
                values = await asyncio.wait_for(
                    self.transport.get(address, credentials, tuple(oids), self.config.timeout_seconds),
                    timeout=self.config.timeout_seconds + .5)
                if not isinstance(values, dict) or set(values) - set(oids):
                    raise IntegrationFailure('invalid_response')
                return values
            except (TimeoutError, IntegrationFailure) as error:
                code = 'timeout' if isinstance(error, TimeoutError) else error.code
                if code not in {'timeout', 'unavailable'} or attempt == self.config.retries:
                    raise IntegrationFailure(code) from None
                await self.sleep(.2 * 2 ** attempt)
            except Exception:
                raise IntegrationFailure('unavailable') from None

    async def collect(self, credentials):
        address = self.config.validate_connection()
        if isinstance(credentials, V2cCredentials) != (self.config.version == 'v2c'):
            raise IntegrationFailure('configuration_invalid')
        answers = []
        for oids in requests(self.config):  # Sequential: one request in flight per device.
            answers.append(await self.one(address, credentials, oids))
        return normalize(self.config, answers), datetime.now(timezone.utc)

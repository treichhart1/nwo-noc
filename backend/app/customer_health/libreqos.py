"""LibreQoS v3.0.10 API0.2.0: exact GET-only bulk contracts.

Reference: LibreQoE/LibreQoS@265d26c2d29f287da64ef08e318254006f40c7af.
No traffic flows, shaping commands, ping/traceroute, undocumented UI endpoints.
"""
import hashlib
import json
import math
import ipaddress
from collections import defaultdict
from app.integrations.read_only import ReadClient, ReadPolicy, IntegrationFailure, LIBREQOS_PATHS

PREFIX = '/api/v3'
PATHS = LIBREQOS_PATHS
SUPPORTED_VERSION = '3.0.10'


def number(value):
    if value is None:
        return None
    if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or not 0<=value<=1e18:
        raise IntegrationFailure('invalid_response')
    return value


def pair(row,key,scale=1):
    value=row.get(key)
    if value is None:
        return {'down':None,'up':None}
    if not isinstance(value,dict):
        raise IntegrationFailure('invalid_response')
    return {leg:None if number(value.get(leg)) is None else value[leg]*scale for leg in ('down','up')}


def identifier(value):
    if not isinstance(value,str) or not 1<=len(value)<=120 or any(ord(c)<32 for c in value):
        raise IntegrationFailure('invalid_response')
    return value


def inventory(rows,cap):
    if not isinstance(rows,list) or len(rows)>10000:
        raise IntegrationFailure('limit_exceeded')
    circuits=defaultdict(set)
    for row in rows:
        if not isinstance(row,dict):
            raise IntegrationFailure('invalid_response')
        circuits[identifier(row.get('circuit_id'))].add(identifier(row.get('device_id')))
    if len(circuits)>cap:
        raise IntegrationFailure('limit_exceeded')
    return {key:hashlib.sha256(json.dumps(sorted(devices),separators=(',',':')).encode()).hexdigest() for key,devices in circuits.items()}


def normalize(rows,identities,cap):
    if not isinstance(rows,list) or len(rows)>cap:
        raise IntegrationFailure('limit_exceeded')
    result={}
    for row in rows:
        if not isinstance(row,dict):
            raise IntegrationFailure('invalid_response')
        key=identifier(row.get('circuit_id'))
        if key in result or key not in identities:
            raise IntegrationFailure('invalid_response')
        throughput=pair(row,'bytes_per_second',8/1_000_000)
        plan=pair(row,'plan_mbps')
        result[key]={
            'throughput_mbps':throughput,'configured_mbps':plan,
            'rtt_p50_ms':pair(row,'rtt_current_p50_nanos',1/1_000_000),
            'tcp_retransmits':pair(row,'tcp_retransmits'),'tcp_packets':pair(row,'tcp_packets'),
            'qoo':pair(row,'qoo'),
            'utilization_percent':{leg:throughput[leg]/plan[leg]*100 if throughput[leg] is not None and plan[leg] else None for leg in ('down','up')},
            'activity_age_seconds':None if number(row.get('last_seen_nanos')) is None else row['last_seen_nanos']/1e9,
            'queue_backlog':None,'queue_delay_ms':None,'queue_drops':None,'ecn_marks':None,'parent_utilization_percent':None,
        }
    return result


def snapshot(origin,allowed_origins,token,cap,*,transport=None):
    policy=ReadPolicy(origin,tuple(allowed_origins),PATHS,True,True,retries=1)
    with ReadClient(policy,headers={'x-bearer':token},transport=transport) as client:
        version,_=client.request(PREFIX+'/version')
        if not isinstance(version,dict) or version.get('schema_version')!=1:
            raise IntegrationFailure('unsupported')
        package=version.get('libreqos') or {}
        api=version.get('lqos_api') or {}
        if not isinstance(package,dict) or not isinstance(api,dict) or package.get('source_version')!=SUPPORTED_VERSION or api.get('version')!='0.2.0':
            raise IntegrationFailure('unsupported')
        devices,_=client.request(PREFIX+'/shaped_devices')
        identities=inventory(devices,cap)
        rows,_=client.request(PREFIX+'/all_circuits_combined')
        values=normalize(rows,identities,cap)
        queues,_=client.request(PREFIX+'/queue_stats_total')
        if not isinstance(queues,dict):
            raise IntegrationFailure('invalid_response')
        global_queues={'drops':pair(queues,'drops'),'ecn_marks':pair(queues,'marks')}
    return {'version':SUPPORTED_VERSION,'identities':identities,'metrics':values,'global_queues':global_queues,'devices':devices}


def mapping_candidates(circuits,services):
    """O(n+m) stable-reference proposals only. Never automatically link by IP/name."""
    index=defaultdict(list)
    for service in services:
        if service.get('circuit_id'):
            index[service['circuit_id']].append(service['service_id'])
    return [{'circuit_id':key,'candidate_service_ids':index[key],'status':'review_required' if len(index[key])==1 else 'ambiguous' if index[key] else 'unmatched'} for key in circuits]


def address_candidates(devices,services):
    """Ephemeral exact host-IP suggestions only. Prefixes/NAT/name guesses never bind."""
    index=defaultdict(set)
    for row in services:
        for value in row.get('ips',[]):
            try:
                index[str(ipaddress.ip_address(value))].add(row['service_id'])
            except ValueError:
                continue
    result=[]
    for row in devices:
        candidates=set()
        for family in ('ipv4','ipv6'):
            entries=row.get(family,[])
            if not isinstance(entries,list) or len(entries)>256:
                raise IntegrationFailure('invalid_response')
            for entry in entries:
                if not isinstance(entry,(list,tuple)) or len(entry)!=2:
                    raise IntegrationFailure('invalid_response')
                try:
                    address=ipaddress.ip_address(entry[0])
                    if entry[1]==address.max_prefixlen:
                        candidates.update(index.get(str(address),set()))
                except ValueError:
                    raise IntegrationFailure('invalid_response') from None
        result.append({'circuit_id':identifier(row.get('circuit_id')),'device_id':identifier(row.get('device_id')),'candidate_service_ids':sorted(candidates),'status':'review_required' if len(candidates)==1 else 'ambiguous' if candidates else 'unmatched','automatic_binding':False})
    return result

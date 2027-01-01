"""Installed Node API contract supplied by operator, OpenAPI0.1.0.

Spec SHA256 ed247eb28db3bcabd55803225b02c2196d0a578dd5bdf646057f8464db8255f7.
No undocumented version probe, opaque-text inference, flows, active probes or writes.
"""
import hashlib
import ipaddress
import json
from .libreqos import identifier as legacy_identifier, number, pair, normalize, inventory
from app.integrations.read_only import ReadClient, ReadPolicy, IntegrationFailure, LIBREQOS_NODE_PATHS

PROFILE='node_2_2_202609081854'
VERSION='2.2.202609081854'
SPEC_SHA256='ed247eb28db3bcabd55803225b02c2196d0a578dd5bdf646057f8464db8255f7'


def identifier(value):
    value=legacy_identifier(value)
    try:value.encode('utf8')
    except UnicodeError:raise IntegrationFailure('invalid_response') from None
    return value


def obj(value):
    if not isinstance(value,dict):raise IntegrationFailure('invalid_response')
    return value


def array(value,cap=10000):
    if not isinstance(value,list) or len(value)>cap:raise IntegrationFailure('invalid_response')
    return value


def boolean(value):
    if not isinstance(value,bool):raise IntegrationFailure('invalid_response')
    return value


def count(value):
    if isinstance(value,bool) or not isinstance(value,int) or not 0<=value<=10**18:
        raise IntegrationFailure('invalid_response')
    return value


def percent(value):
    value=number(value)
    if value is not None and value>100:raise IntegrationFailure('invalid_response')
    return value


def stable_identity(circuit):
    return hashlib.sha256(json.dumps([PROFILE,identifier(circuit),'reviewed_circuit_id'],separators=(',',':')).encode()).hexdigest()


def circuit_metrics(rows,cap):
    array(rows,cap);identities={}
    for row in rows:
        key=identifier(obj(row).get('circuit_id'))
        if key in identities:raise IntegrationFailure('invalid_response')
        identities[key]=stable_identity(key)
    metrics=normalize(rows,identities,cap)
    for row in rows:
        key=row['circuit_id'];m=metrics[key]
        for field in ('bytes_per_second','tcp_retransmits','tcp_packets','rtt_current_p50_nanos'):
            values=row.get(field)
            if values is not None:
                for leg in ('down','up'):
                    if obj(values).get(leg) is not None:count(values[leg])
        # QoO is a vendor score, not a documented percentage. Preserve finite
        # nonnegative observations above100 without interpreting or alerting.
        m['qoo']={leg:number(m['qoo'][leg]) for leg in ('down','up')}
        m['qoo_validity']='unverified_provider_score_not_alert_input'
        # The schema calls this both an age and a boot-relative timestamp. Do not
        # manufacture an inactivity duration without a verified clock contract.
        m['last_seen_nanos']=None if row.get('last_seen_nanos') is None else count(row['last_seen_nanos']);m['activity_age_seconds']=None
        m['parent_node']=identifier(row['parent_node']) if row.get('parent_node') else None
        m['tcp_retransmission_percent']={leg:100*m['tcp_retransmits'][leg]/m['tcp_packets'][leg]
            if m['tcp_retransmits'][leg] is not None and m['tcp_packets'][leg] else None for leg in ('down','up')}
        m['measurement_scope']='observed_traffic_not_speed_test_or_end_to_end_packet_loss'
        m['identity_basis']='operator_reviewed_stable_circuit_id; device_identity_not_inferred'
    return identities,metrics


def traffic(value):
    value=obj(value)
    shaped=pair(value,'shaped_bits_per_second',1e-6)
    unshaped=pair(value,'unshaped_bits_per_second',1e-6)
    total=pair(value,'total_bits_per_second',1e-6)
    reported=pair(value,'shaped_percentage')
    for leg in ('down','up'):
        percent(reported[leg])
        if all(v[leg] is not None for v in (shaped,unshaped,total)) and abs(shaped[leg]+unshaped[leg]-total[leg])>max(.000001,total[leg]*.001):
            raise IntegrationFailure('invalid_response')
    return {'shaped_mbps':shaped,'unshaped_mbps':unshaped,'total_mbps':total,
        'reported_shaped_percent':reported,
        'derived_unshaped_percent':{leg:unshaped[leg]/total[leg]*100 if total[leg] and unshaped[leg] is not None else None for leg in ('down','up')},
        'unknown_ips_are_customers':False}


def tree(value):
    nodes=[];seen=set()
    for entry in array(obj(value).get('summary')):
        if not isinstance(entry,list) or len(entry)!=2:raise IntegrationFailure('invalid_response')
        key=count(entry[0]);r=obj(entry[1])
        if key in seen:raise IntegrationFailure('invalid_response')
        seen.add(key)
        def tup(name,scale=1):
            v=r.get(name)
            if v is None:return {'down':None,'up':None}
            if not isinstance(v,list) or len(v)!=2:raise IntegrationFailure('invalid_response')
            return {leg:None if number(x) is None else x*scale for leg,x in zip(('down','up'),v)}
        nodes.append({'node_id':key,'name':identifier(r.get('name')),
            'parents':[count(x) for x in array(r.get('parents',[]),100)],
            'throughput_mbps':tup('current_throughput_bits_per_second',1e-6),
            'capacity_mbps':tup('max_permitted_throughput_mbps'),
            'tcp_retransmission_percent':tup('current_retransmits_percent'),
            'cake_drops_percent':tup('current_cake_drops_percent'),
            'cake_ecn_marks_percent':tup('current_cake_ecn_marks_percent'),
            'rtt_median_ms':number(r.get('tcp_round_trip_time_ms_median')),
            'physical_tower_association':'not_inferred'})
    return nodes


def qoo(value):
    value=obj(value);blocks=obj(value.get('blocks'));series={}
    for leg,key in [('down','download_total'),('up','upload_total')]:
        series[leg]=[number(x) for x in array(blocks.get(key),15)]
    latest={leg:number(obj(value.get('latest')).get(leg)) for leg in ('down','up')}
    return {'latest':latest,'blocks':series,'validity':'unverified_not_alert_input',
        'asymmetric_constant_pattern':series['down']==[0]*15 and series['up']==[100]*15}


def system(value):
    value=obj(value)
    return {'cpu_percent':[percent(x) for x in array(value.get('cpu_usage'),1024)],
        'cpu_count':count(value.get('num_cpus')),'ram_total_bytes':count(value.get('total_ram')),
        'ram_used_bytes':count(value.get('ram_used'))}


def capacity(value):
    value=obj(value);out={}
    for kind in ('circuits','nodes'):
        section=obj(value.get(kind));rows=array(section.get(kind));result=[]
        for r in rows:
            r=obj(r);key=identifier(r.get('circuit_id')) if kind=='circuits' else count(r.get('node_id'))
            result.append({'id':key,'throughput_mbps':{'down':count(r.get('current_download_bps'))/1e6,'up':count(r.get('current_upload_bps'))/1e6},
                'capacity_mbps':{'down':count(r.get('max_download_bps'))/1e6,'up':count(r.get('max_upload_bps'))/1e6},
                'utilization_percent':{'down':number(r.get('download_utilization_percent')),'up':number(r.get('upload_utilization_percent'))},
                'at_capacity':boolean(r.get('at_capacity'))})
        out[kind]=result
    return out


def retransmissions(value):
    value=obj(value);out={}
    for kind in ('circuits','nodes'):
        section=obj(value.get(kind));rows=array(section.get(kind));result=[]
        for r in rows:
            r=obj(r);key=r.get('circuit_id') if kind=='circuits' else r.get('node_id')
            if key is not None:key=identifier(key) if kind=='circuits' else count(key)
            result.append({'id':key,'percent':{'down':number(r.get('retransmit_percentage_download')),'up':number(r.get('retransmit_percentage_upload'))},
                'high_retransmits':boolean(r.get('high_retransmits')),'end_to_end_packet_loss':None})
        out[kind]=result
    return out


def snapshot(origin,allowed_origins,token,cap,*,transport=None):
    policy=ReadPolicy(origin,tuple(allowed_origins),LIBREQOS_NODE_PATHS,True,True,retries=1)
    statuses={};network={'contract_profile':PROFILE,'spec_sha256':SPEC_SHA256,
        'version_verification':'operator_reported; no documented version endpoint',
        'api_access':'observed_this_poll_only; post_trial_access_unverified',
        'free_local_eligibility':'documented_up_to_1000_valid_mapped_circuits; not_an_entitlement_certificate',
        'opaque_routes':{'unknown_ips':'unavailable_schema_is_text_only; counts_from_device_counts',
            'all_circuits':'unavailable_schema_is_text_only',
            'raw_queue_data':'unavailable_schema_is_text_only; no_individual_polling'},
        'insight_required_for_local_history':False}
    with ReadClient(policy,headers={'x-bearer':token},transport=transport) as client:
        rows,_=client.request('/all_circuits_combined');identities,metrics=circuit_metrics(rows,cap)
        statuses['/all_circuits_combined']='available'
        def read(path,parser):
            try:
                data,_=client.request(path);result=parser(data);statuses[path]='available';return result
            except IntegrationFailure as exc:
                if exc.code=='authentication_failed':raise
                statuses[path]=exc.code;return None
        devices=read('/shaped_devices',lambda x:array(x))
        # Empty inventory is not evidence of deletion. Stable circuit IDs are
        # explicitly reviewed; device names and IPs never authorize association.
        if devices:
            for key in inventory(devices,cap):identities.setdefault(key,stable_identity(key))
        queues=read('/queue_stats_total',lambda x:{'drops':pair(obj(x),'drops'),'ecn_marks':pair(x,'marks')}) or {'drops':{'down':None,'up':None},'ecn_marks':{'down':None,'up':None}}
        network['traffic']=read('/shaped_unshaped_traffic',traffic)
        state=read('/status_snapshot',lambda x:obj(x))
        if state:
            network['service_ok']=boolean(state.get('ok'))
            if not network['service_ok']:raise IntegrationFailure('unavailable')
            network['system']=system(state['system']) if state.get('system') is not None else None
        else:network['system']=None
        network['cpu_percent']=read('/cpu_usage',lambda x:[percent(v) for v in array(x,1024)])
        network['ram']=read('/ram_usage',lambda x:{'total_bytes':count(obj(x).get('total')),'used_bytes':count(x.get('used'))})
        network['circuit_counts']=read('/circuit_count',lambda x:{'active':count(obj(x).get('count')),'configured':count(x.get('configured_count'))})
        if network['circuit_counts'] and network['circuit_counts']['configured']>cap:raise IntegrationFailure('limit_exceeded')
        network['device_counts']=read('/device_counts',lambda x:{'shaped':count(obj(x).get('shaped_devices')),'unknown_ips':count(x.get('unknown_ips'))})
        network['nodes']=read('/tree_summary',tree)
        network['qoo']=read('/qoo',qoo)
        network['capacity']=read('/capacity_status',capacity)
        network['retransmissions']=read('/retransmit_status',retransmissions)
        network['scheduler']=read('/scheduler_status',lambda x:{'running':boolean(obj(x).get('running')),'error_present':bool(x.get('error'))})
        network['bakery']=read('/bakery_status',lambda x:{'managed_circuits':count(obj(obj(x).get('currentState')).get('activeCircuits'))})
        network['stormguard']=read('/stormguard_status',lambda x:[{'site':identifier(obj(v).get('site')),'limits_mbps':{'down':count(v.get('download_limit'))/1e6,'up':count(v.get('upload_limit'))/1e6}} for v in array(x)])
        def warnings(value):
            result=[]
            for v in array(value,1000):
                v=obj(v);message=v.get('message')
                if v.get('level') not in ('Info','Warning','Error') or not isinstance(message,str) or len(message)>4096:raise IntegrationFailure('invalid_response')
                try:encoded=message.encode('utf8')
                except UnicodeError:raise IntegrationFailure('invalid_response') from None
                result.append({'level':v['level'],'message_sha256':hashlib.sha256(encoded).hexdigest()})
            return result
        network['warnings']=read('/warnings',warnings)
        network['urgent']=read('/urgent/status',lambda x:{'present':boolean(obj(x).get('has_urgent')),'count':count(x.get('count'))})
    network['capabilities']=statuses;network['active_rollups']=len(metrics)
    network['inventory_empty']=devices==[]
    network['collection_complete']=all(v=='available' for v in statuses.values())
    nodes={}
    for n in network.get('nodes') or []:nodes.setdefault(n['name'],[]).append(n)
    for m in metrics.values():
        matched=nodes.get(m.get('parent_node'),[])
        if len(matched)==1:
            n=matched[0]
            m['parent_utilization_percent']={leg:n['throughput_mbps'][leg]/n['capacity_mbps'][leg]*100 if n['throughput_mbps'][leg] is not None and n['capacity_mbps'][leg] else None for leg in ('down','up')}
            m['parent_scope']='unique_logical_node_name; not_a_physical_tower_or_backhaul_claim'
    return {'version':VERSION,'identities':identities,'metrics':metrics,'global_queues':queues|{'network':network},
        'devices':devices or [],'rollups':rows}


def proposals(rollups,services):
    """Exact host-address candidates only; no customer/name/prefix inference."""
    index={}
    for service in services:
        for address in service.get('ips',[]):
            try:index.setdefault(str(ipaddress.ip_address(address)),set()).add(service['service_id'])
            except ValueError:continue
    result=[]
    for row in rollups:
        ids=set()
        for address in array(row.get('ip_addrs',[]),256):
            if not isinstance(address,str):raise IntegrationFailure('invalid_response')
            try:ids.update(index.get(str(ipaddress.ip_address(address)),set()))
            except ValueError:continue
        result.append({'circuit_id':identifier(row['circuit_id']),'device_id':None,'candidate_service_ids':sorted(ids)[:10],
            'truncated':len(ids)>10,'status':'review_required' if len(ids)==1 else 'ambiguous' if ids else 'unmatched','automatic_binding':False})
    return result

"""Synthetic installed-contract fixtures; no production keys, records or access."""
from copy import deepcopy
import json
import time
import httpx
import pytest
from app.customer_health import node_api
from app.customer_health.service import findings
from app.integrations.read_only import IntegrationFailure,ReadPolicy,ReadClient,LIBREQOS_NODE_PATHS


def fixture(count=1):
    rows=[{'circuit_id':f'synthetic-{i}','circuit_name':'Synthetic circuit','parent_node':'Synthetic logical root',
        'device_names':['Synthetic radio'],'ip_addrs':[f'2001:db8::{i+1:x}'],'plan_mbps':{'down':100,'up':20},
        'bytes_per_second':{'down':12_000_000,'up':0},'rtt_current_p50_nanos':{'down':125_000_000,'up':None},
        'tcp_retransmits':{'down':7,'up':0},'tcp_packets':{'down':100,'up':0},'qoo':{'down':0,'up':100},
        'last_seen_nanos':900_000_000_000_000} for i in range(count)]
    node={'name':'Synthetic logical root','parents':[],'type':'site','immediate_parent':None,
        'max_permitted_throughput_mbps':[1000,100],'current_throughput_bits_per_second':[950_000_000,0],
        'current_packets_per_second':[1000,0],'current_tcp_packets_per_second':[1000,0],
        'current_udp_packets_per_second':[0,0],'current_icmp_packets':[0,0],
        'current_cake_drops_percent':[2,0],'current_cake_ecn_marks_percent':[3,0],
        'current_retransmits_percent':[7,0],'tcp_round_trip_time_ms_median':125,'tcp_round_trip_time_ms_95th':150}
    return {'/all_circuits_combined':rows,'/shaped_devices':[],
        '/queue_stats_total':{'drops':{'down':12,'up':0},'marks':{'down':3,'up':0}},
        '/shaped_unshaped_traffic':{'shaped_bits_per_second':{'down':100_000_000,'up':90_000_000},'unshaped_bits_per_second':{'down':900_000_000,'up':10_000_000},'total_bits_per_second':{'down':1_000_000_000,'up':100_000_000},'shaped_percentage':{'down':10,'up':90}},
        '/status_snapshot':{'ok':True,'system':{'cpu_usage':[10,20],'num_cpus':2,'total_ram':8_000_000_000,'ram_used':2_000_000_000},'users':None,'throughput':None},
        '/cpu_usage':[10,20],'/ram_usage':{'total':8_000_000_000,'used':2_000_000_000},
        '/circuit_count':{'count':count,'configured_count':count},'/device_counts':{'shaped_devices':count+1,'unknown_ips':4},
        '/tree_summary':{'summary':[[1,node]]},'/qoo':{'key':'global','entity_kind':'global','label':'Synthetic only','latest':{'down':0,'up':100},'blocks':{'download_total':[0]*15,'upload_total':[100]*15}},
        '/capacity_status':{'circuits':{'circuits':[],'circuits_at_capacity_count':0,'capacity_threshold_percent':90},'nodes':{'nodes':[],'nodes_at_capacity_count':0,'capacity_threshold_percent':90}},
        '/retransmit_status':{'circuits':{'circuits':[],'high_retransmit_count':0,'retransmit_threshold_percent':5},'nodes':{'nodes':[],'high_retransmit_count':0,'retransmit_threshold_percent':5}},
        '/scheduler_status':{'running':True,'error':None},'/bakery_status':{'currentState':{'activeCircuits':count}},
        '/stormguard_status':[{'site':'Synthetic logical root','download_limit':1_000_000_000,'upload_limit':100_000_000}],
        '/warnings':[{'level':'Warning','message':'Synthetic diagnostic only'}],'/urgent/status':{'has_urgent':False,'count':0}}


def transport(data=None,*,seen=None,statuses=None):
    data=fixture() if data is None else data
    def handle(request):
        assert request.method=='GET' and request.url.path in LIBREQOS_NODE_PATHS
        assert request.headers['x-bearer']=='synthetic-token'
        if seen is not None:seen.append(request.url.path)
        return httpx.Response((statuses or {}).get(request.url.path,200),json=data.get(request.url.path),headers={'Retry-After':'0'})
    return httpx.MockTransport(handle)


def fetch(data=None,cap=1000,**kwargs):
    return node_api.snapshot('https://shaper.example.invalid',['https://shaper.example.invalid'],'synthetic-token',cap,transport=transport(data,**kwargs))


def test_installed_contract_empty_inventory_units_and_circuit_identity():
    seen=[];data=fixture();r=fetch(data,seen=seen);m=r['metrics']['synthetic-0'];n=r['global_queues']['network']
    assert len(seen)==18 and len(set(seen))==18 and '/api/v3/version' not in seen
    assert m['throughput_mbps']=={'down':96,'up':0} and m['rtt_p50_ms']=={'down':125,'up':None}
    assert m['activity_age_seconds'] is None and m['last_seen_nanos']==900_000_000_000_000
    assert m['tcp_retransmission_percent']=={'down':7,'up':None} and m['queue_drops'] is None
    assert m['parent_utilization_percent']=={'down':95,'up':0}
    assert n['traffic']['derived_unshaped_percent']=={'down':90,'up':10}
    assert n['nodes'][0]['tcp_retransmission_percent']['down']==7
    assert n['inventory_empty'] and r['identities']['synthetic-0']==node_api.stable_identity('synthetic-0')
    assert n['qoo']['asymmetric_constant_pattern'] and 'qoo' not in str(findings(m,True))
    assert n['opaque_routes']['unknown_ips'].startswith('unavailable')
    data['/all_circuits_combined'][0]['ip_addrs']=['192.0.2.5']
    assert fetch(data)['identities']==r['identities']


@pytest.mark.parametrize('status',[401,403])
def test_entitlement_or_key_failure_anywhere_invalidates_entire_poll(status):
    with pytest.raises(IntegrationFailure,match='authentication_failed'):fetch(statuses={'/qoo':status})


def test_missing_optional_endpoint_is_not_zero_or_renamed_probe():
    seen=[];r=fetch(seen=seen,statuses={'/urgent/status':404,'/ram_usage':503})
    n=r['global_queues']['network'];assert n['urgent'] is None and n['ram'] is None
    assert n['capabilities']['/urgent/status']=='unsupported' and not n['collection_complete']
    assert '/urgent_status' not in seen and n['api_access'].startswith('observed_this_poll_only')


@pytest.mark.parametrize('bad',[float('nan'),float('inf'),True,-1,'123'])
def test_malformed_circuit_values_reject_without_fabricating_zero(bad):
    rows=fixture()['/all_circuits_combined'];rows[0]['bytes_per_second']['down']=bad
    with pytest.raises(IntegrationFailure):node_api.circuit_metrics(rows,1000)


def test_null_zero_qoo_isolation_and_duplicate_circuits():
    rows=fixture()['/all_circuits_combined'];rows[0]['qoo']={'down':0,'up':None};rows[0]['bytes_per_second']={'down':0,'up':0}
    rows[0]['tcp_retransmits']={'down':0,'up':0}
    _,m=node_api.circuit_metrics(rows,1000);assert m['synthetic-0']['qoo']=={'down':0,'up':None}
    assert not findings(m['synthetic-0'],True)
    with pytest.raises(IntegrationFailure):node_api.circuit_metrics(rows*2,1000)


@pytest.mark.parametrize('path',['/reload_libreqos','/clear_hot_cache','/config/json','/dump_active_flows','/ping_ip/192.0.2.1','/raw_queue_data/x','/urgent_status','/network_json/update'])
def test_writable_keys_cannot_expand_independent_operation_allowlist(path):
    with ReadClient(ReadPolicy('https://shaper.example.invalid',('https://shaper.example.invalid',),LIBREQOS_NODE_PATHS,True,True),transport=transport()) as c:
        with pytest.raises(IntegrationFailure,match='operation_denied'):c.request(path)
        with pytest.raises(IntegrationFailure,match='operation_denied'):c.request('/all_circuits_combined',method='POST')


def test_exact_ip_candidates_ambiguous_and_no_automatic_links():
    rows=fixture()['/all_circuits_combined'];services=[{'service_id':1,'ips':['2001:db8::1']}]
    assert node_api.proposals(rows,services)[0]['candidate_service_ids']==[1]
    services.append({'service_id':2,'ips':['2001:db8::1']})
    assert node_api.proposals(rows,services)[0]['status']=='ambiguous'
    assert node_api.proposals(rows,services)[0]['automatic_binding'] is False
    rows[0]['ip_addrs']=['2001:db8::/64'];assert node_api.proposals(rows,services)[0]['status']=='unmatched'


@pytest.mark.parametrize('count',[500,1000,2500])
def test_bulk_capacity_constant_requests_no_live_entitlement_claim(count):
    seen=[];start=time.perf_counter();r=fetch(fixture(count),cap=count,seen=seen)
    assert len(r['metrics'])==count and len(seen)==18
    print(json.dumps({'synthetic_circuits':count,'http_requests':len(seen),'elapsed_seconds':time.perf_counter()-start,'live_entitlement_certified':False}))


def test_reviewed_capacity_cannot_be_bypassed_by_small_active_set():
    d=fixture();d['/circuit_count']['configured_count']=2000
    with pytest.raises(IntegrationFailure,match='limit_exceeded'):fetch(d,cap=1000)


def test_oversize_response_tls_failure_and_timeout_are_sanitized():
    def oversized(request):
        return httpx.Response(200, content=b"x"*(2*1024*1024+1))
    with pytest.raises(IntegrationFailure,match='response_too_large'):
        node_api.snapshot('https://shaper.example.invalid',['https://shaper.example.invalid'],'synthetic-token',1000,transport=httpx.MockTransport(oversized))
    for error in (httpx.ConnectError('secret private endpoint'),httpx.ReadTimeout('secret timeout')):
        def failing(request):raise error
        with pytest.raises(IntegrationFailure) as exc:
            node_api.snapshot('https://shaper.example.invalid',['https://shaper.example.invalid'],'synthetic-token',1000,transport=httpx.MockTransport(failing))
        assert 'secret' not in str(exc.value)


def test_installed_profile_requires_exact_https_origin_and_no_query():
    with pytest.raises(IntegrationFailure):
        node_api.snapshot('http://shaper.example.invalid',['http://shaper.example.invalid'],'synthetic-token',1000,transport=transport())
    with ReadClient(ReadPolicy('https://shaper.example.invalid',('https://shaper.example.invalid',),LIBREQOS_NODE_PATHS,True,True),transport=transport()) as c:
        with pytest.raises(IntegrationFailure,match='operation_denied'):c.request('/all_circuits_combined?token=private')


def test_qoo_is_an_unverified_score_not_a_percentage_limit():
    data=fixture();data['/all_circuits_combined'][0]['qoo']['down']=101.5
    data['/qoo']['latest']['down']=101.5;data['/qoo']['blocks']['download_total']=[101.5]*15
    original=deepcopy(data);result=fetch(data)
    assert data==original and result['metrics']['synthetic-0']['qoo']['down']==101.5
    assert result['global_queues']['network']['qoo']['latest']['down']==101.5
    assert result['global_queues']['network']['qoo']['blocks']['down']==[101.5]*15
    assert all('qoo' not in finding['pattern'] for finding in findings(result['metrics']['synthetic-0'],True))


@pytest.mark.parametrize('field',['bytes_per_second','tcp_retransmits','tcp_packets','rtt_current_p50_nanos'])
def test_integral_wire_measurements_reject_fractional_counts(field):
    rows=fixture()['/all_circuits_combined'];rows[0][field]['down']=1.5
    with pytest.raises(IntegrationFailure,match='invalid_response'):node_api.circuit_metrics(rows,1000)


def test_integer_address_is_not_reinterpreted_as_an_ipv4_candidate():
    rows=fixture()['/all_circuits_combined'];rows[0]['ip_addrs']=[1]
    with pytest.raises(IntegrationFailure,match='invalid_response'):
        node_api.proposals(rows,[{'service_id':1,'ips':['0.0.0.1']}])


@pytest.mark.parametrize('field',['circuit_id','parent_node'])
def test_invalid_unicode_identifier_fails_before_database_persistence(field):
    rows=fixture()['/all_circuits_combined'];rows[0][field]='invalid-\ud800'
    with pytest.raises(IntegrationFailure,match='invalid_response'):node_api.circuit_metrics(rows,1000)


def test_invalid_warning_unicode_is_unavailable_not_a_worker_exception():
    data=fixture();data['/warnings'][0]['message']='invalid-\ud800'
    # Model an escaped malformed wire string; httpx's JSON encoder correctly
    # refuses to emit an unpaired surrogate as literal UTF8.
    def escaped(request):
        return httpx.Response(200,content=json.dumps(data[request.url.path],ensure_ascii=True).encode('ascii'),headers={'Content-Type':'application/json'})
    result=node_api.snapshot('https://shaper.example.invalid',['https://shaper.example.invalid'],'synthetic-token',1000,transport=httpx.MockTransport(escaped))
    assert result['global_queues']['network']['warnings'] is None
    assert result['global_queues']['network']['capabilities']['/warnings']=='invalid_response'

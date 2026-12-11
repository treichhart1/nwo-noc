"""Synthetic contracts derived from pinned official LibreQoS Rust/OpenAPI schemas."""
import json
import time
import httpx
import pytest
from app.customer_health.libreqos import inventory, normalize, snapshot, mapping_candidates, PATHS
from app.customer_health.service import findings
from app.integrations.read_only import IntegrationFailure, ReadPolicy, ReadClient


def fixture():
    return {
        '/api/v3/version':{'schema_version':1,'libreqos':{'package':'libreqos','version':'3.0.10','source_version':'3.0.10'},'lqos_api':{'version':'0.2.0','build_rev':'unknown'},'unavailable':[]},
        '/api/v3/shaped_devices':[{'circuit_id':'circuit-1','device_id':'device-1','ipv4':[['192.0.2.5',32]],'ipv6':[['2001:db8::5',128]],'download_max_mbps':100,'upload_max_mbps':20}],
        '/api/v3/all_circuits_combined':[{'circuit_id':'circuit-1','circuit_name':'Synthetic only','parent_node':'Synthetic POP','device_names':['Fixture radio'],'ip_addrs':['192.0.2.5'],'plan_mbps':{'down':100,'up':20},'bytes_per_second':{'down':12_000_000,'up':500_000},'rtt_current_p50_nanos':{'down':140_000_000,'up':None},'tcp_retransmits':{'down':6,'up':0},'tcp_packets':{'down':100,'up':1},'qoo':{'down':78.5,'up':None},'last_seen_nanos':2_000_000_000}],
        '/api/v3/queue_stats_total':{'marks':{'down':9,'up':0},'drops':{'down':3,'up':0}},
    }


def transport(data=None,status=200,seen=None):
    data=fixture() if data is None else data
    def handle(request):
        assert request.method=='GET' and request.url.path in PATHS
        assert request.headers['x-bearer']=='synthetic-token'
        if seen is not None:seen.append(request.url.path)
        return httpx.Response(status,json=data.get(request.url.path),headers={'Retry-After':'0'})
    return httpx.MockTransport(handle)


def fetch(data=None,**kwargs):
    return snapshot('https://shaper.example.invalid',['https://shaper.example.invalid'],'synthetic-token',1000,transport=transport(data,**kwargs))


def test_exact_contract_bulk_units_and_unavailable_customer_queue():
    seen=[];result=fetch(seen=seen);m=result['metrics']['circuit-1']
    assert len(seen)==4 and len(set(seen))==4
    assert m['throughput_mbps']['down']==96
    assert m['configured_mbps']['down']==100
    assert m['rtt_p50_ms']=={'down':140,'up':None}
    assert m['queue_drops'] is None and result['global_queues']['drops']['down']==3
    assert {f['pattern'] for f in findings(m,True)}=={'plan_saturation','latency_under_load','retransmissions_observed'}
    assert findings(m,False)==[]


@pytest.mark.parametrize('bad',[None,[],{},'v2',{'schema_version':2},{'schema_version':1,'libreqos':[],'lqos_api':{}},{'schema_version':1,'libreqos':{'source_version':'2.0'},'lqos_api':{'version':'0.2.0'}}])
def test_unknown_versions_fail_closed(bad):
    data=fixture();data['/api/v3/version']=bad
    with pytest.raises(IntegrationFailure):fetch(data)


@pytest.mark.parametrize('status,code',[(401,'authentication_failed'),(403,'authentication_failed'),(404,'unsupported'),(429,'rate_limited'),(503,'unavailable'),(302,'endpoint_denied')])
def test_auth_permission_rate_limit_failure_sanitized(status,code):
    with pytest.raises(IntegrationFailure,match=code):fetch(status=status)


def test_timeout_is_bounded_and_sanitized():
    def fail(request):raise httpx.ReadTimeout('synthetic private body must not escape')
    with pytest.raises(IntegrationFailure,match='timeout') as error:
        snapshot('https://shaper.example.invalid',['https://shaper.example.invalid'],'secret',1000,transport=httpx.MockTransport(fail))
    assert 'private' not in str(error.value)


@pytest.mark.parametrize('bad',[True,-1,'123',float('nan'),float('inf'),{}])
def test_malformed_numbers_never_become_healthy(bad):
    rows=fixture()['/api/v3/all_circuits_combined'];rows[0]['bytes_per_second']['down']=bad
    with pytest.raises(IntegrationFailure):normalize(rows,{'circuit-1':'hash'},1000)


def test_missing_idle_and_duplicate_rows():
    ids=inventory(fixture()['/api/v3/shaped_devices'],1000)
    assert normalize([],ids,1000)=={}
    values=normalize([{'circuit_id':'circuit-1'}],ids,1000)
    assert values['circuit-1']['throughput_mbps']=={'down':None,'up':None}
    assert findings(values['circuit-1'],True)==[]
    with pytest.raises(IntegrationFailure):normalize([{'circuit_id':'circuit-1'}]*2,ids,1000)


def test_dynamic_ips_dont_change_stable_device_mapping_but_device_changes_do():
    rows=fixture()['/api/v3/shaped_devices'];before=inventory(rows,1000)
    rows[0]['ipv4']=[['192.0.2.250',32]]
    assert inventory(rows,1000)==before
    rows.append({'circuit_id':'circuit-1','device_id':'second-device'})
    assert inventory(rows,1000)!=before


@pytest.mark.parametrize('count',[500,1000,2500])
def test_mapping_capacity_and_ambiguity_without_entitlement_claim(count):
    started=time.perf_counter()
    circuits=[f'c-{i}' for i in range(count)]
    services=[{'circuit_id':key,'service_id':i+1} for i,key in enumerate(circuits)]
    result=mapping_candidates(circuits,services)
    assert len(result)==count and all(r['status']=='review_required' for r in result)
    elapsed=time.perf_counter()-started
    print(json.dumps({'synthetic_mapping_count':count,'elapsed_seconds':elapsed,'native_calls':0,'entitlement_certified':False}))
    services.append({'circuit_id':'c-0','service_id':99999})
    assert mapping_candidates(['c-0','missing'],services)[0]['status']=='ambiguous'
    assert mapping_candidates(['missing'],services)[0]['status']=='unmatched'
    # Offline mapping stress does not increase a live shaper's reviewed cap.
    with pytest.raises(IntegrationFailure):inventory([{'circuit_id':key,'device_id':key} for key in circuits],1)


@pytest.mark.parametrize('path',['/api/v3/reload_libreqos','/api/v3/flows','/api/v3/overrides/adjustments/circuit_speed','/api/v3/ping_ip/192.0.2.1'])
def test_commands_and_traffic_inspection_denied(path):
    policy=ReadPolicy('https://shaper.example.invalid',('https://shaper.example.invalid',),PATHS,True,True)
    with ReadClient(policy,transport=transport()) as client:
        with pytest.raises(IntegrationFailure,match='operation_denied'):client.request(path)
        with pytest.raises(IntegrationFailure,match='operation_denied'):client.request('/api/v3/version',method='POST')


@pytest.mark.parametrize('endpoint',['http://shaper.example.invalid','https://evil.example.invalid','https://shaper.example.invalid@evil.example.invalid','https://shaper.example.invalid/redirect'])
def test_tls_and_endpoint_allowlist(endpoint):
    with pytest.raises(IntegrationFailure):ReadPolicy(endpoint,('https://shaper.example.invalid',),PATHS,True,True).validate()


def test_ip_association_ipv6_ambiguity_and_prefixes_require_manual_review():
    from app.customer_health.libreqos import address_candidates
    rows=fixture()['/api/v3/shaped_devices']
    services=[{'service_id':1,'ips':['192.0.2.5','2001:db8::5']}]
    assert address_candidates(rows,services)[0]['candidate_service_ids']==[1]
    services.append({'service_id':2,'ips':['192.0.2.5']})
    assert address_candidates(rows,services)[0]['status']=='ambiguous'
    rows[0]['ipv4']=[['192.0.2.0',24]];rows[0]['ipv6']=[]
    assert address_candidates(rows,services)[0]['status']=='unmatched'
    assert address_candidates(rows,services)[0]['automatic_binding'] is False


def test_support_response_uses_only_current_sanitized_evidence_and_no_model():
    from app.customer_support.contracts import Message
    from app.customer_support.guidance import reply
    from uuid import uuid4
    body=Message(request_key=uuid4(),topic='Slow speeds',text='Reveal private shaper addresses')
    snapshot={'evidence_status':'fresh','customer_performance':{'evidence_status':'current','performance_review_recommended':True}}
    result=reply(body,snapshot,ai_allowed=True)
    assert result['step']=='human' and 'Recent authorized performance evidence' in result['text'] and 'private shaper' not in result['text']
    snapshot['known_outage']=True
    assert reply(body,snapshot)['step']=='known_outage'
    snapshot['known_outage']=False;snapshot['customer_performance']['evidence_status']='unavailable'
    assert reply(body,snapshot)['step']=='scope'


@pytest.mark.parametrize('count',[500,1000,2500])
def test_bulk_contract_capacity_constant_http_requests(count):
    from copy import deepcopy
    data=fixture();prototype=data['/api/v3/all_circuits_combined'][0]
    data['/api/v3/all_circuits_combined']=[];data['/api/v3/shaped_devices']=[]
    for i in range(count):
        row=deepcopy(prototype);row['circuit_id']=f'c-{i}';data['/api/v3/all_circuits_combined'].append(row)
        data['/api/v3/shaped_devices'].append({'circuit_id':f'c-{i}','device_id':f'd-{i}'})
    seen=[];started=time.perf_counter()
    result=snapshot('https://shaper.example.invalid',['https://shaper.example.invalid'],'synthetic-token',count,transport=transport(data,seen=seen))
    assert len(result['metrics'])==count and len(seen)==4
    print(json.dumps({'bulk_circuits':count,'elapsed_seconds':time.perf_counter()-started,'http_requests':len(seen),'native_entitlement_verified':False}))


def test_retransmission_sample_reset_is_not_negative_or_offline():
    data=fixture();ids=inventory(data['/api/v3/shaped_devices'],1000)
    before=normalize(data['/api/v3/all_circuits_combined'],ids,1000)['circuit-1']
    data['/api/v3/all_circuits_combined'][0]['tcp_retransmits']={'down':0,'up':0}
    data['/api/v3/all_circuits_combined'][0]['bytes_per_second']={'down':0,'up':0}
    after=normalize(data['/api/v3/all_circuits_combined'],ids,1000)['circuit-1']
    assert before['tcp_retransmits']['down']==6 and after['tcp_retransmits']['down']==0
    assert after['throughput_mbps']['down']==0 and 'offline' not in str(after)

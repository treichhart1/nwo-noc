"""Pure minimization/reconciliation; no native persistence or live certification."""
from copy import deepcopy
import json
import pytest
from app.customers.powercode_projection import minimize,reconcile_rows,compare_id_sets,equipment_review,normalize_speeds
from app.integrations.read_only import IntegrationFailure
from tests.powercode_native_fixtures import inventory,CANARY,PACKAGES


def test_structural_owner_observations_are_synthetic_not_hardcoded_runtime_requirements():
    f=inventory()
    accounts=minimize("/uapi/customer/byStatus",f["accounts"])
    directory=minimize("/uapi/customer/customers",{"customers":f["directory"]})["customers"]
    a=reconcile_rows(accounts,"CustomerID");d=reconcile_rows(directory,"id")
    assert (a["unique_ids"],d["received"],d["unique_ids"],d["excess_rows"])==(429,442,429,13)
    assert compare_id_sets(a,d)=={"matched":429,"account_only":[],"directory_only":[],"directory_review_required":[]}
    services=[s for account in accounts for s in account["services"]]
    assert len(services)==459 and len({s["ServiceID"] for s in services})==13
    definitions={s["ServiceID"]:s["service"] for s in services}
    assert sum(bool(v.get("internetInfo")) for v in definitions.values())==9
    e=minimize("/uapi/equipment/equipments",{"equipment":f["equipment"]})["equipment"]
    sites=minimize("/uapi/network/sites",{"sites":f["sites"]})["sites"]
    r=equipment_review(e,sites)
    assert (r["equipment_count"],r["site_count"],r["referenced_site_count"])==(633,65,44)
    assert sum(v["parent_equipment_id"] is not None for v in e)==432
    assert len(r["unreferenced_site_ids"])==21 and not r["cycle_equipment_ids"] and not r["issues"]
    assert len({v["ip_address"] for v in e})==633 and len({v["mac_address"] for v in e})==633
    assert not r["automatic_binding"]
    assert len(f["tickets"])==686


def test_recursive_allowlist_drops_sensitive_and_unverified_subtrees_without_mutation():
    f=inventory();before=deepcopy(f)
    values=[
        minimize("/uapi/customer/byStatus",f["accounts"]),
        minimize("/uapi/customer/customers",{"customers":f["directory"],"payment":CANARY}),
        minimize("/uapi/equipment/equipments",{"equipment":f["equipment"]}),
        minimize("/uapi/network/sites",{"sites":f["sites"]}),
        minimize("/uapi/tickets/tickets",{"tickets":f["tickets"],"totalCount":686,"page":1,"pageSize":100}),
    ]
    assert CANARY not in json.dumps(values)
    assert "contacts" not in values[0][0] and "addresses" not in values[0][0]
    assert f==before
    assert values[0][0]["services"][0]["Quanity"]==1
    assert "Discription" in values[0][0]["services"][0]["service"]


def test_conflicting_directory_variants_are_retained_not_first_row_wins():
    rows=[{"id":7,"address":"Synthetic address A"},{"id":7,"address":"Synthetic address B"},{"id":7,"address":"Synthetic address B"}]
    r=reconcile_rows(rows,"id")
    assert r["unique_ids"]==1 and r["excess_rows"]==2 and r["review_required"]==["7"]
    assert len(r["variants"]["7"])==2
    a=reconcile_rows([{"CustomerID":8}],"CustomerID")
    assert compare_id_sets(a,r)["account_only"]==["8"] and compare_id_sets(a,r)["directory_only"]==["7"]


def test_equipment_cycles_missing_parents_duplicate_addresses_and_unreferenced_sites():
    rows=[{"id":1,"parent_equipment_id":2,"site_id":1,"ip_address":"192.0.2.10","mac_address":"02:10:00:00:00:01"},
        {"id":2,"parent_equipment_id":1,"site_id":2,"ip_address":"192.0.2.10","mac_address":"0210.0000.0001"},
        {"id":3,"parent_equipment_id":999,"ip_address":"invalid","mac_address":"not-a-mac"}]
    r=equipment_review(rows,[{"id":1},{"id":4}])
    assert r["cycle_equipment_ids"]==["1","2"] and r["duplicate_ip_equipment_groups"]==[["1","2"]]
    assert r["duplicate_mac_equipment_groups"]==[["1","2"]]
    assert {v["code"] for v in r["issues"]}=={"missing_site","missing_parent","invalid_ip_address","invalid_mac_address"}
    assert r["unreferenced_site_ids"]==["4"] and not r["automatic_binding"]


@pytest.mark.parametrize("ident",[True,None,0,-1,{},[],1.5,"../42"])
def test_invalid_source_ids_fail_closed(ident):
    with pytest.raises(IntegrationFailure):
        reconcile_rows([{"id":ident}],"id")


def test_missing_null_empty_and_unknown_relationships_are_not_fabricated():
    raw={"ID":1,"LocationID":None,"UploadRate":None,"DownloadRate":None,"accessPoint":[],
        "backhaul":[{"password":CANARY}],"equipmentStatus":[],"address":[],"IMSI":CANARY}
    result=minimize("/uapi/customer/equipment/equipment",[raw])[0]
    assert result=={"ID":1,"LocationID":None,"UploadRate":None,"DownloadRate":None}
    assert "missing_field" not in result
    assert minimize("/uapi/customer/equipment/equipment",[])==[]


@pytest.mark.parametrize("row",PACKAGES)
def test_raw_and_explicitly_configured_speed_units_are_separate(row):
    ident,down,up,burst_down,burst_up,ad,au=row
    raw={"ServiceID":ident,"MaxIn":down,"MaxOut":up,"BurstIn":burst_down,"BurstOut":burst_up,
        "AdvertisedDownload":ad,"AdvertisedUpload":au,"TechnologyType":70 if ident==37 else 0}
    pending=normalize_speeds(raw)
    assert pending["raw"]==raw and pending["configured_mbps"] is None and pending["technology"]=="unverified"
    normalized=normalize_speeds(raw,approved_unit="kbps",approved_maxin_direction="download",approved_advertised_unit="kbps")
    assert float(normalized["configured_mbps"]["down"])==down/1000
    assert float(normalized["configured_mbps"]["up"])==up/1000
    assert normalized["advertised_mbps"]["down"] is None if ad is None else float(normalized["advertised_mbps"]["down"])==float(ad)/1000
    assert normalized["raw"]["AdvertisedDownload"]==ad


@pytest.mark.parametrize("bad",[float("nan"),float("inf"),{},["secret"]])
def test_invalid_known_scalar_does_not_become_zero(bad):
    with pytest.raises(IntegrationFailure):
        minimize("/uapi/customer/byStatus",[{"CustomerID":1,"services":[{"service":{"internetInfo":{"MaxIn":bad}}}]}])



def test_advertised_unit_conflict_requires_separate_review():
    raw={"MaxIn":30000,"MaxOut":15000,"AdvertisedDownload":"25000.000"}
    pending=normalize_speeds(raw,approved_unit="kbps",approved_maxin_direction="download")
    assert pending["configured_mbps"]["down"] == "30"
    assert pending["advertised_mbps"] is None
    assert pending["raw"] == raw


@pytest.mark.parametrize('path,payload',[
    ('/uapi/customer/byStatus',[None]),
    ('/uapi/customer/byStatus',[{'CustomerID':1,'services':[None]}]),
    ('/uapi/customer/customers',{'customers':[None]}),
    ('/uapi/customer/equipment/equipment',[None]),
    ('/uapi/equipment/equipments',{'equipment':[None]}),
    ('/uapi/network/sites',{'sites':[None]}),
    ('/uapi/tickets/tickets',{'tickets':[None],'page':1,'pageSize':100,'totalCount':1}),
])
def test_null_record_entries_are_rejected_before_sync_code(path,payload):
    with pytest.raises(IntegrationFailure,match='invalid_response'):
        minimize(path,payload)

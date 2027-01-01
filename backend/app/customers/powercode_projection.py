"""Recursive operational-field projection of owner-observed read envelopes.

This is minimization, not a complete native schema or a persistence API. Nested
contact/address/relationship layouts remain excluded until their contract is
available. Approved PII/ticket text still requires scoped encryption downstream.
"""
from collections import defaultdict
from decimal import Decimal
import hashlib
import ipaddress
import json
import math
import re

from app.integrations.read_only import IntegrationFailure

S = "scalar"
SPEEDS = {k:S for k in ("AdvertisedDownload","AdvertisedUpload","MaxIn","MaxOut","BurstIn","BurstOut","CIR","SlowIn","SlowOut","RateMultiplier","TechnologyType","MobileService","TypicalLatency","ServiceID")}
PACKAGE = {**{k:S for k in ("ID","Discription","ISPDescription","Type","Status","ServiceCategoryID")}, "internetInfo":SPEEDS}
ASSIGNMENT = {**{k:S for k in ("ID","CustomerID","ServiceID","Quanity","BillingStatus","NextBillTime")}, "service":PACKAGE}
ACCOUNT = {**{k:S for k in ("CustomerID","CustomerNum","FirstName","LastName","CompanyName","AccountTypeID","CustomerGroupID","Status","ActivationDate","ArchiveDate","contractExpiration")}, "services":[ASSIGNMENT]}
DIRECTORY = {k:S for k in ("id","name","email","phone","address","city","state","zip","status")}
CUSTOMER_EQUIPMENT = {k:S for k in ("ID","Name","MACAddress","IPAddress","IPV6Prefix","DeviceType","LocationID","EndUserID","OwnerID","UploadRate","DownloadRate")}
EQUIPMENT = {k:S for k in ("id","name","site_id","ip_address","mac_address","equipment_type","manufacturer","model","snmp_version","snmp_configured","parent_equipment_id")}
SITE = {k:S for k in ("id","name","address","city","state","zip","latitude","longitude","site_type","status")}
TICKET = {k:S for k in ("TicketID","TicketUID","CustomerID","Type","Summary","Description","ResponsibleUser","Agent","ResponsibleGroupID","GroupName","Status","StatusID","Priority","Urgent","Category","TicketType","Created","FollowUp","CompanyName","LastActivity","IdleTime")}
SCHEMAS = {
    "/uapi/customer/byStatus":[ACCOUNT],
    "/uapi/customer/customers":{"customers":[DIRECTORY]},
    "/uapi/customer/equipment/equipment":[CUSTOMER_EQUIPMENT],
    "/uapi/equipment/equipments":{"equipment":[EQUIPMENT]},
    "/uapi/network/sites":{"sites":[SITE]},
    "/uapi/tickets/tickets":{"tickets":[TICKET],"totalCount":S,"page":S,"pageSize":S},
}


def project(value, schema, budget):
    budget[0] -= 1
    if budget[0] < 0:
        raise IntegrationFailure("limit_exceeded")
    if value is None:
        return None
    if schema == S:
        if isinstance(value,str):
            if len(value)>8192:
                raise IntegrationFailure("response_too_large")
            if "\u0000" in value:
                raise IntegrationFailure("invalid_response")
            try:
                value.encode("utf8")
            except UnicodeError:
                raise IntegrationFailure("invalid_response") from None
            return value
        if isinstance(value,(int,bool)):
            if isinstance(value,int) and not isinstance(value,bool) and abs(value)>10**30:
                raise IntegrationFailure("invalid_response")
            return value
        if isinstance(value,float) and math.isfinite(value) and abs(value)<=10**30:
            return value
        raise IntegrationFailure("invalid_response")
    if isinstance(schema,list) and isinstance(value,list):
        if len(value)>10000:
            raise IntegrationFailure("limit_exceeded")
        if any(not isinstance(record,dict) for record in value):
            raise IntegrationFailure("invalid_response")
        return [project(v,schema[0],budget) for v in value]
    if isinstance(schema,dict) and isinstance(value,dict):
        return {k:project(value[k],child,budget) for k,child in schema.items() if k in value}
    raise IntegrationFailure("invalid_response")


def minimize(path, response):
    if path not in SCHEMAS:
        raise IntegrationFailure("operation_denied")
    if response is None:
        raise IntegrationFailure("invalid_response")
    return project(response,SCHEMAS[path],[100000])


def source_id(value):
    if isinstance(value,bool) or not isinstance(value,(int,str)) or not re.fullmatch(r"[0-9]{1,18}",str(value)) or int(value)<=0:
        raise IntegrationFailure("invalid_response")
    return str(value)


def reconcile_rows(rows, key):
    """Return exact distinct variants; never choose a conflicting first row."""
    if not isinstance(rows,list) or len(rows)>10000:
        raise IntegrationFailure("limit_exceeded")
    variants=defaultdict(dict)
    for row in rows:
        if not isinstance(row,dict) or key not in row:
            raise IntegrationFailure("invalid_response")
        identifier=source_id(row[key])
        raw=json.dumps(row,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
        variants[identifier][hashlib.sha256(raw).hexdigest()]=row
    return {"received":len(rows),"unique_ids":len(variants),"excess_rows":len(rows)-len(variants),
        "review_required":[k for k,v in variants.items() if len(v)>1],
        "variants":{k:list(v.values()) for k,v in variants.items()}}


def compare_id_sets(accounts,directory):
    a=set(accounts["variants"]);d=set(directory["variants"])
    return {"matched":len(a&d),"account_only":sorted(a-d),"directory_only":sorted(d-a),
        "directory_review_required":directory["review_required"]}


def mac(value):
    if not isinstance(value,str):
        raise ValueError()
    if not any(re.fullmatch(p,value) for p in (
        r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}",
        r"(?:[0-9a-fA-F]{2}-){5}[0-9a-fA-F]{2}",
        r"(?:[0-9a-fA-F]{4}[.]){2}[0-9a-fA-F]{4}",r"[0-9a-fA-F]{12}")):
        raise ValueError()
    value=re.sub("[:.\\-]","",value).lower()
    return ":".join(value[n:n+2] for n in range(0,12,2))


def equipment_review(equipment,sites):
    """Advisory graph checks, not NOC equipment creation or automatic bindings."""
    devices=reconcile_rows(equipment,"id");locations=reconcile_rows(sites,"id")
    rows={k:v[0] for k,v in devices["variants"].items() if len(v)==1}
    parents={};ips=defaultdict(list);macs=defaultdict(list);referenced=set();issues=[]
    for ident,variants in locations['variants'].items():
        for row in variants:
            for field,bound in (('latitude',90),('longitude',180)):
                value=row.get(field)
                if value is not None:
                    try:
                        if isinstance(value,bool) or not -bound<=float(value)<=bound:
                            raise ValueError()
                    except (TypeError,ValueError,OverflowError):
                        issues.append({'site_id':ident,'code':'invalid_'+field})
    for ident,row in rows.items():
        for field,table,normalize in (("ip_address",ips,ipaddress.ip_address),("mac_address",macs,mac)):
            value=row.get(field)
            if value in (None,""):
                continue
            try:
                if not isinstance(value,str):raise ValueError()
                table[str(normalize(value))].append(ident)
            except ValueError:
                issues.append({"equipment_id":ident,"code":"invalid_"+field})
        value=row.get("site_id")
        if value is not None:
            site=source_id(value);referenced.add(site)
            if site not in locations["variants"]:
                issues.append({"equipment_id":ident,"code":"missing_site"})
        value=row.get("parent_equipment_id")
        if value is not None:
            parent=source_id(value);parents[ident]=parent
            if parent not in rows:
                issues.append({"equipment_id":ident,"code":"missing_parent"})
    seen=set();cycles=set()
    for ident in rows:
        path=[];position={};cursor=ident
        while cursor in rows and cursor not in seen:
            if cursor in position:
                cycles.update(path[position[cursor]:]);break
            position[cursor]=len(path);path.append(cursor);cursor=parents.get(cursor)
        seen.update(path)
    return {"equipment_count":devices["unique_ids"],"site_count":locations["unique_ids"],
        "referenced_site_count":len(referenced),"unreferenced_site_ids":sorted(set(locations["variants"])-referenced),
        "conflicting_equipment_ids":devices["review_required"],"conflicting_site_ids":locations["review_required"],
        "cycle_equipment_ids":sorted(cycles),"issues":issues,
        "duplicate_ip_equipment_groups":[v for v in ips.values() if len(v)>1],
        "duplicate_mac_equipment_groups":[v for v in macs.values() if len(v)>1],
        "automatic_binding":False}


def normalize_speeds(internet_info, *, approved_unit=None, approved_maxin_direction=None, approved_advertised_unit=None):
    """Raw values are separate; no unit/direction or TechnologyType inference."""
    raw=minimize("/uapi/customer/byStatus",[{"services":[{"service":{"internetInfo":internet_info}}]}])[0]["services"][0]["service"]["internetInfo"]
    allowed=approved_unit=="kbps" and approved_maxin_direction=="download"
    result={"raw":raw,"normalization":"operator_configuration_required","advertised_mbps":None,
        "configured_mbps":None,"burst_mbps":None,"technology":"unverified"}
    if not allowed:return result
    def speed(key, divisor=1000):
        value=raw.get(key)
        if value is None:return None
        try:
            if isinstance(value,bool):raise ValueError()
            parsed=Decimal(str(value))
            if not parsed.is_finite() or not 0<=parsed<=1000000000:raise ValueError()
            return format(parsed/divisor,"f")
        except (ValueError,ArithmeticError):
            raise IntegrationFailure("invalid_response") from None
    result.update(normalization="explicit_operator_unit_direction",
        advertised_mbps=({"down":speed("AdvertisedDownload", 1000 if approved_advertised_unit=="kbps" else 1),
            "up":speed("AdvertisedUpload", 1000 if approved_advertised_unit=="kbps" else 1)}
            if approved_advertised_unit in {"kbps", "mbps"} else None),
        configured_mbps={"down":speed("MaxIn"),"up":speed("MaxOut")},
        burst_mbps={"down":speed("BurstIn"),"up":speed("BurstOut")})
    return result

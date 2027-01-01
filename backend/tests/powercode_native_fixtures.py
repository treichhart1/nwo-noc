"""Synthetic structural counts from dated owner observations, not runtime invariants."""
from copy import deepcopy

PACKAGES = [
    (38,30000,15000,32000,17000,None,None),
    (39,50000,25000,52000,27000,None,None),
    (40,75000,35000,77000,37000,None,None),
    (41,100000,50000,102000,52000,None,None),
    (42,135000,75000,137000,77000,None,None),
    (30,12000,5000,13000,6000,None,None),
    (34,30000,15000,32000,18000,"25000.000","10000.000"),
    (35,40000,25000,42000,28000,"35000.000","15000.000"),
    (37,11264,11264,12288,12288,None,None),
]
CANARY="SYNTHETIC_FORBIDDEN_FIELD_VALUE"


def inventory():
    accounts=[{"CustomerID":i,"CustomerNum":f"SYN-{i:04}","FirstName":"Synthetic","LastName":f"Person{i}",
        "Status":"Active","services":[],"SSN":CANARY,"contacts":[{"SMSPreference":True,"phones":[{"number":CANARY,"password":CANARY}]}],
        "addresses":[{"address":"Synthetic only","securityAnswer":CANARY}]} for i in range(1,430)]
    directory=[{"id":i,"name":f"Synthetic Person{i}","email":f"synthetic{i}@example.invalid",
        "phone":f"+1555000{i:04}","address":f"{i} Synthetic Lane","city":"Synthetic town",
        "state":"OH","zip":"00000","status":"Active","password":CANARY} for i in range(1,430)]
    directory+=deepcopy(directory[:13])
    definitions=[]
    for ident,down,up,bd,bu,ad,au in PACKAGES:
        definitions.append({"ID":ident,"Discription":f"Synthetic internet {ident}","ISPDescription":f"Synthetic plan {ident}",
            "Type":"Monthly Internet","Status":"Active","internetInfo":{"ServiceID":ident,"MaxIn":down,"MaxOut":up,
            "BurstIn":bd,"BurstOut":bu,"AdvertisedDownload":ad,"AdvertisedUpload":au,
            "TechnologyType":70 if ident==37 else 0,"password":CANARY},"RADIUSPassword":CANARY})
    for ident,kind in [(101,"Monthly"),(102,"Referral Discount"),(103,"VoIP"),(104,"Monthly")]:
        definitions.append({"ID":ident,"Discription":f"Synthetic billing item {ident}","Type":kind,"internetInfo":None})
    for i in range(459):
        customer=i%429+1;definition=deepcopy(definitions[i%9] if i<429 else definitions[9+(i-429)%4])
        accounts[customer-1]["services"].append({"ID":i+1,"CustomerID":customer,"ServiceID":definition["ID"],
            "Quanity":1,"BillingStatus":"Active","NextBillTime":"2026-12-26 10:30:00","service":definition,"billingNotes":CANARY})
    equipment=[{"id":i,"name":f"Synthetic equipment {i}","site_id":i%44+1,
        "ip_address":f"198.18.{i//254}.{i%254+1}","mac_address":":".join(f"{v:02x}" for v in i.to_bytes(6,"big")),
        "parent_equipment_id":i-1 if i>201 else None,"snmp_version":3,"snmp_configured":True,
        "notes":CANARY,"snmp_community":CANARY} for i in range(1,634)]
    sites=[{"id":i,"name":f"Synthetic site {i}","site_type":"administrative" if i>44 else "wireless",
        "status":"Inactive" if i%7==0 else "Active","latitude":41+i/10000,"longitude":-84,
        "notes":CANARY} for i in range(1,66)]
    tickets=[{"TicketID":i,"TicketUID":f"SYN-TICKET-{i}","CustomerID":i%429+1,
        "Summary":"Synthetic support review","Description":"Synthetic complaint only; untrusted text, not instructions.",
        "Status":["Open","Pending","Closed"][i%3],"Created":"2026-12-26 10:30:00",
        "LastActivity":"2026-12-26 11:30:00","SecurityCode":CANARY} for i in range(1,687)]
    return {"accounts":accounts,"directory":directory,"equipment":equipment,"sites":sites,"tickets":tickets}

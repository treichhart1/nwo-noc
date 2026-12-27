"""Canonical private fields using the existing owned notification vault key.

AES-SIV is deterministic to retain exact phone equality/dedup semantics. This
leaks equality (not plaintext) within a field; private DB/RBAC/backups still apply.
No crypto cache survives a call/transaction. Native ingestion requires enabled
encryption and complete legacy backfill; offline legacy fixtures remain separate.
"""
import base64
import hmac
import hashlib
import re
import time
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESSIV
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
from cryptography.exceptions import InvalidTag
from sqlalchemy import Text,select,cast,or_
from sqlalchemy.types import TypeDecorator
from app.core.config import settings
from app.notifications.secrets import cipher

PREFIX="nocpii1:"
VALID_PHONE="nocpii1v:"


def enabled():
    return settings.customer_pii_encryption_enabled is True


def key():
    path=settings.notifications_vault_key_file
    p=Path(path)
    if not p.is_absolute() or any(item.is_symlink() for item in (p,*p.parents)):
        raise ValueError('Absolute non-symlink application key required')
    cipher(path)  # Existing regular-file/ownership/private-mode/size checks.
    return base64.urlsafe_b64decode(Path(path).read_bytes().strip())


def digest(domain,value):
    return hmac.new(key(),(domain+"\0"+value).encode(),hashlib.sha256).hexdigest()


def context(field):
    raw=HKDF(algorithm=hashes.SHA256(),length=64,salt=None,
        info=("nwo-noc:canonical-pii:v1:"+field).encode()).derive(key())
    return AESSIV(raw)


def seal(field,value):
    if value is None:return None
    if not isinstance(value,str) or len(value)>8192 or "\0" in value:
        raise ValueError("Invalid bounded private field")
    prefix=VALID_PHONE if field=="customer.phone" and re.fullmatch(r"\+[1-9][0-9]{7,14}",value) else PREFIX
    try:
        encoded=context(field).encrypt(value.encode(),[field.encode()])
    except UnicodeError:
        raise ValueError("Invalid private field") from None
    return prefix+base64.urlsafe_b64encode(encoded).decode()


def unseal(field,value):
    if value is None:return None
    prefix=next((p for p in (PREFIX,VALID_PHONE) if value.startswith(p)),None)
    if not prefix:return value  # Backfill/read-only review of legacy records.
    try:
        data=base64.urlsafe_b64decode(value[len(prefix):].encode())
        result=context(field).decrypt(data,[field.encode()]).decode()
        if prefix==VALID_PHONE and (field!="customer.phone" or not re.fullmatch(r"\+[1-9][0-9]{7,14}",result)):
            raise ValueError()
        return result
    except (InvalidTag,ValueError,UnicodeError):
        raise ValueError("Canonical private data unavailable; verify vault custody") from None


class PrivateText(TypeDecorator):
    impl=Text
    cache_ok=True
    def __init__(self,field):
        super().__init__();self.field=field
    def process_bind_param(self,value,dialect):
        return seal(self.field,value) if enabled() else value
    def process_result_value(self,value,dialect):
        return unseal(self.field,value)


def valid_phone_expression(column):
    raw=cast(column,Text)
    return or_(raw.like(VALID_PHONE+"%"),raw.op("~")(r"^[+][1-9][0-9]{7,14}$"))


def name_matches(db,query):
    """Exact literal Unicode-insensitive matching over a bounded private scan."""
    from app.customers.models import CustomerAccount
    if not enabled():return None
    start=time.monotonic();needle=query.lower();found=[]
    rows=db.execute(select(CustomerAccount.id,CustomerAccount.name).order_by(CustomerAccount.id).limit(50001)).all()
    if len(rows)>50000:raise ValueError("Private customer search bound exceeded")
    for ident,name in rows:
        if time.monotonic()-start>5:raise ValueError("Private customer search timed out; narrow the query")
        if name and needle in name.lower():found.append(ident)
    return found


def email_match(column,index,value):
    legacy=cast(column,Text)
    from sqlalchemy import func
    terms=[func.lower(legacy)==value.lower()]
    if enabled():terms.append(index==digest("customer.email.lookup",value.lower()))
    return or_(*terms)


def backfill(db,*,limit=1000):
    """Caller owns a maintenance/offline transaction and authorization/lock."""
    from app.customers.models import CustomerAccount,CustomerService
    from sqlalchemy import update
    if not enabled() or not settings.offline_mode or not 1<=limit<=1000:
        raise ValueError("Approved offline private-store migration required")
    key()
    count=0
    for model,fields in [(CustomerAccount,("name","phone","email")),(CustomerService,("address",))]:
        conditions=[]
        for f in fields:
            raw=cast(getattr(model,f),Text)
            conditions.append(raw.is_not(None)&~raw.like(PREFIX+"%")&~raw.like(VALID_PHONE+"%"))
        if model is CustomerAccount:
            conditions.extend([model.phone_identity.is_(None)&cast(model.phone,Text).like(VALID_PHONE+"%"),
                model.email_identity.is_(None)&cast(model.email,Text).like(PREFIX+"%")])
        rows=list(db.scalars(select(model).where(or_(*conditions)).order_by(model.id).limit(limit-count)))
        for row in rows:
            values={f:getattr(row,f) for f in fields}
            if model is CustomerAccount:
                values["email_identity"]=digest("customer.email.lookup",row.email.lower()) if row.email is not None else None
                from app.notifications.sms_identity import contact_hash
                from app.customers.contracts import e164
                values['phone_identity']=contact_hash(e164(row.phone)) if e164(row.phone) else None
            db.execute(update(model).where(model.id==row.id).values(**values))
            count+=1
        if count>=limit:break
    db.expire_all()
    return count


def remaining_plaintext(db):
    from app.customers.models import CustomerAccount,CustomerService
    from sqlalchemy import func
    result=0
    for model,fields in [(CustomerAccount,("name","phone","email")),(CustomerService,("address",))]:
        conditions=[]
        for f in fields:
            raw=cast(getattr(model,f),Text)
            conditions.append(raw.is_not(None)&~raw.like(PREFIX+"%")&~raw.like(VALID_PHONE+"%"))
        if model is CustomerAccount:
            conditions.extend([model.phone_identity.is_(None)&cast(model.phone,Text).like(VALID_PHONE+"%"),
                model.email_identity.is_(None)&cast(model.email,Text).like(PREFIX+"%")])
        result+=db.scalar(select(func.count()).select_from(model).where(or_(*conditions))) or 0
    return result

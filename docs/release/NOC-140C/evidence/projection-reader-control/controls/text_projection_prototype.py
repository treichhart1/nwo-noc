"""Experimental one-pass text projection; not repository code or acceptance."""
import json
from pydantic_core import SchemaValidator,core_schema as cs
from types import SimpleNamespace
from datetime import timezone

def build(identity):
    def record(fields):return cs.typed_dict_schema({k:cs.typed_dict_field(v,required=True) for k,v in fields.items()},extra_behavior='forbid',strict=True)
    finite=cs.union_schema([cs.int_schema(strict=True,ge=-(2**63),le=2**64-1),cs.float_schema(strict=True,allow_inf_nan=False)],mode='left_to_right')
    context=cs.nullable_schema(cs.union_schema([cs.str_schema(strict=True),cs.int_schema(strict=True),cs.float_schema(strict=True,allow_inf_nan=False)],mode='left_to_right'))
    point=record({'series':cs.str_schema(strict=True),'metrics':cs.dict_schema(cs.str_schema(strict=True),cs.nullable_schema(finite),strict=True),'radio_status':cs.nullable_schema(cs.str_schema(strict=True)),'context':cs.nullable_schema(cs.tuple_variable_schema(context,strict=True)),'link_id':cs.nullable_schema(cs.int_schema(strict=True)),'ethernet_status':cs.nullable_schema(cs.str_schema(strict=True))})
    return SchemaValidator(record({'version':cs.chain_schema([cs.int_schema(strict=True),cs.literal_schema([1])]),'validator':cs.chain_schema([cs.str_schema(strict=True),cs.literal_schema([identity])]),'points':cs.list_schema(point,strict=True,max_length=65)}),config=cs.CoreConfig(cache_strings='keys'))

def reader(validator,legacy):
    def decode(row):
        raw=row.verified_projection
        if not isinstance(raw,str):return legacy(row)
        try:payload=validator.validate_json(raw)
        except ValueError:return legacy(SimpleNamespace(verified_projection=json.loads(raw),id=row.id,sampled_at=row.sampled_at))
        points=payload['points']
        if not points:return []
        at=row.sampled_at;at=at.replace(tzinfo=timezone.utc) if at.tzinfo is None else at.astimezone(timezone.utc)
        # Every dictionary is newly parsed and validated in this call. Only the
        # immutable JSON text lives on the row; no mutable trusted cache exists.
        for point in points:point['at']=at;point['source_id']=row.id
        return points
    return decode

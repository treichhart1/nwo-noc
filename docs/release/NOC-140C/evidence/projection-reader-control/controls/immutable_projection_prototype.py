"""Unqualified compatibility/CPU prototype; no repository changes."""
from dataclasses import dataclass
from types import MappingProxyType,SimpleNamespace
from datetime import datetime,timezone
import json,math,time
from pydantic_core import SchemaValidator,core_schema as cs

@dataclass(frozen=True,slots=True,init=False)
class Point:
    series: str
    metrics: object
    radio_status: object
    context: object
    link_id: object
    ethernet_status: object
    def __init__(self):raise TypeError('Private validated result')

@dataclass(frozen=True,slots=True,init=False)
class Facts:
    version: int
    validator: str
    points: tuple
    def __init__(self):raise TypeError('Private validated result')

def dataclass_schema(cls,fields):
    return cs.dataclass_schema(cls,cs.dataclass_args_schema(cls.__name__,[cs.dataclass_field(name,schema) for name,schema in fields],extra_behavior='forbid'),fields=[name for name,_ in fields],frozen=True,slots=True)

def build(identity):
    finite=cs.union_schema([cs.int_schema(strict=True,ge=-(2**63),le=2**64-1),cs.float_schema(strict=True,allow_inf_nan=False)],mode='left_to_right')
    context_value=cs.nullable_schema(cs.union_schema([cs.str_schema(strict=True),cs.int_schema(strict=True),cs.float_schema(strict=True,allow_inf_nan=False)],mode='left_to_right'))
    point=dataclass_schema(Point,[('series',cs.str_schema(strict=True)),('metrics',cs.no_info_after_validator_function(MappingProxyType,cs.dict_schema(cs.str_schema(strict=True),cs.nullable_schema(finite),strict=True))),('radio_status',cs.nullable_schema(cs.str_schema(strict=True))),('context',cs.nullable_schema(cs.tuple_variable_schema(context_value,strict=True))),('link_id',cs.nullable_schema(cs.int_schema(strict=True))),('ethernet_status',cs.nullable_schema(cs.str_schema(strict=True)))])
    return SchemaValidator(dataclass_schema(Facts,[('version',cs.chain_schema([cs.int_schema(strict=True),cs.literal_schema([1])])),('validator',cs.literal_schema([identity])),('points',cs.tuple_variable_schema(point,max_length=65,strict=True))]),config=cs.CoreConfig(cache_strings='keys'))

def restore(row,facts):
    if not facts.points:return []
    at=row.sampled_at
    at=at.replace(tzinfo=timezone.utc) if at.tzinfo is None else at.astimezone(timezone.utc)
    return [{'series':p.series,'metrics':dict(p.metrics),'radio_status':p.radio_status,'context':p.context,'link_id':p.link_id,'ethernet_status':p.ethernet_status,'at':at,'source_id':row.id} for p in facts.points]

if __name__=='__main__':
    import os,sys
    os.environ.setdefault('DATABASE_URL','sqlite://');os.environ.setdefault('SECRET_KEY','offline-parser-control-only-not-production-key')
    from app.services.monitoring_projection import decode,VALIDATOR_ID
    validator=build(VALIDATOR_ID)
    cases=[]
    for n in range(30):
        point={'series':'microwave:1:'+str(n),'metrics':{'signal':-60.25,'capacity':100.5,'uptime':n*30,'temperature':30.,'noise':None,'modulation':8},'radio_status':'up','context':['racom','ray3',n,None,2.1],'link_id':n+1,'ethernet_status':'up'}
        cases.append(json.dumps({'version':1,'validator':VALIDATOR_ID,'points':[point for _ in range(1+n%3)]}))
    row=SimpleNamespace(id=1,sampled_at=datetime.now(timezone.utc))
    def old(raw):
        row.verified_projection=json.loads(raw);return decode(row)
    def new(raw):
        try:return restore(row,validator.validate_json(raw))
        except ValueError:return old(raw)
    for raw in cases:assert old(raw)==new(raw)
    for n in [2**64-1,2**64,2**100,10**100,-2**100]:
        p=json.loads(cases[0]);p['points'][0]['metrics']['capacity']=n;raw=json.dumps(p)
        assert new(raw)==old(raw) and type(new(raw)[0]['metrics']['capacity']) is type(old(raw)[0]['metrics']['capacity'])
    for field,value in [('radio_status',{'legacy':'value'}),('link_id',True),('context',['\ud800']),('context',[float('inf')])]:
        p=json.loads(cases[0]);p['points'][0][field]=value;raw=json.dumps(p);assert new(raw)==old(raw)
    f=validator.validate_json(cases[0])
    try:f.points[0].metrics['signal']=0
    except TypeError:pass
    else:raise AssertionError('Mutable metrics')
    try:f.points[0].series='changed'
    except (AttributeError,TypeError):pass
    else:raise AssertionError('Mutable point')
    measurements=[]
    for label in ['old','new','new','old']:
        fn=old if label=='old' else new;started=time.process_time()
        for n in range(100000):fn(cases[n%len(cases)])
        measurements.append({'codec':label,'cpu_seconds':time.process_time()-started})
    from pathlib import Path
    out={'scope':'UNQUALIFIED same-hardware codec control only; not monitoring acceptance','calls_per_trial':100000,'measurements':measurements,'positive_and_fallback_equivalence':'PASS','immutable_facts':'PASS'}
    Path('/workspace/noc140c-evidence/IMMUTABLE-PROJECTION-CONTROL.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))

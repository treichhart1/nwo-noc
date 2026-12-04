"""Per-call schema metadata reuse must preserve every provenance rejection."""
import ast
from pathlib import Path
import subprocess
from types import SimpleNamespace
from datetime import datetime, timezone

import pytest
from app.core.config import settings
from app.services import radio_observation as radio, microwave_model as microwave
from app.services.monitoring_collectors import synthetic

BASELINE='415125e94cba15d9d720229d99d4405f17f02c18'


def original(module,cls,name):
    path='backend/app/services/'+module.__name__.rsplit('.',1)[-1]+'.py'
    source=subprocess.check_output(['git','show',BASELINE+':'+path],cwd=Path(__file__).resolve().parents[2],text=True,timeout=10)
    owner=next(n for n in ast.parse(source).body if isinstance(n,ast.ClassDef) and n.name==cls)
    node=next(n for n in owner.body if isinstance(n,ast.FunctionDef) and n.name==name)
    node.decorator_list=[]
    scope=dict(vars(module));exec(compile(ast.Module(body=[node],type_ignores=[]),'accepted_'+cls,'exec'),scope)
    return scope[name]


@pytest.fixture(scope='module')
def accepted():
    return {name:original(module,name,method) for module,name,method in [
        (radio,'RadioObservation','provenance'),(microwave,'MicrowaveObservation','provenance'),
        (microwave,'CarrierObservation','availability')]}


def outcome(function,value):
    copy=value.model_copy(deep=True)
    try:
        result=function(copy)
        assert result is copy
        return ('accepted',copy.model_dump())
    except (ValueError,TypeError,KeyError,AttributeError) as error:
        return ('rejected',type(error),str(error))


@pytest.mark.parametrize('vendor',['Ubiquiti','Cambium','Racom','Aviat'])
@pytest.mark.parametrize('mode',['normal','weak','missing','low_snr','capacity','overheat','utilization','fallback','outage','ethernet'])
def test_validations_and_corrupted_provenance_match_baseline(monkeypatch,accepted,vendor,mode):
    for key,value in {'offline_mode':True,'app_env':'staging','synthetic_monitoring_enabled':True}.items():
        monkeypatch.setattr(settings,key,value)
    device=SimpleNamespace(id=1,source='synthetic',vendor=vendor)
    class FixtureDB:
        def get(self,*args):return device
        def scalar(self,*args):return SimpleNamespace(id=7)
    env=synthetic(FixtureDB(),SimpleNamespace(device_id=1,fixture={'mode':mode,'latency_ms':0}),datetime(2026,12,1,tzinfo=timezone.utc))
    cls=radio.RadioObservation if env.format=='radio' else microwave.MicrowaveObservation
    value=cls.model_validate(env.payload)
    cases=[value]
    def changed(attribute,fn):
        copy=value.model_copy(deep=True);fn(getattr(copy,attribute));cases.append(copy)
    changed('unavailable',lambda d:d.update(not_a_metric='missing'))
    changed('original_units',lambda d:d.pop(next(iter(d))))
    changed('original_values',lambda d:d.update(not_a_metric=1))
    numeric=next((key for key,v in value.original_values.items() if isinstance(v,(float,int)) and value.original_units[key]!='enum'),None)
    if numeric:
        for invalid in [True,float('inf'),1e300]:
            changed('original_values',lambda d,v=invalid:d.update({numeric:v}))
    for case in cases:
        assert outcome(accepted[cls.__name__],case)==outcome(cls.provenance,case)
    if isinstance(value,microwave.MicrowaveObservation):
        for carrier in value.carriers.values():
            cases=[carrier]
            copy=carrier.model_copy(deep=True);copy.unavailable['not_a_metric']='missing';cases.append(copy)
            copy=carrier.model_copy(deep=True);copy.alarms['not_an_alarm']='active';cases.append(copy)
            copy=carrier.model_copy(deep=True);copy.alarms['signal_low']='active';cases.append(copy)
            for case in cases:
                assert outcome(accepted['CarrierObservation'],case)==outcome(microwave.CarrierObservation.availability,case)

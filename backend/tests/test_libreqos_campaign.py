"""Synthetic native-shaped evidence exercises approval guards; no live delivery."""
from datetime import timedelta
from uuid import uuid4
from sqlalchemy import select
from app.customer_support import campaigns
from app.customer_health import node_api
from app.customer_health.models import HealthServer,HealthBinding,HealthSample
from app.customer_support.models import now
from app.notifications import service as ns
from app.notifications.models import NotificationDelivery
from test_support_campaigns import audience,spec,configured,context,pg_database
from test_libreqos_node import fixture
import pytest


def test_libreqos_proactive_review_rejects_fixture_qoo_stale_and_revoked_source(audience):
    factory,ids=audience;at=now()
    with factory.begin() as db:
        server=HealthServer(name='Synthetic proactive '+uuid4().hex,origin='https://shaper.example.invalid',credential='synthetic-unread-opaque-fixture',enabled=True,approved=True,status='connected',contract_profile=node_api.PROFILE,last_success_at=at)
        db.add(server);db.flush()
        db.add(HealthBinding(server_id=server.id,circuit_id='synthetic-0',service_id=ids['service'],approved_by=ids['user'],inventory_digest=node_api.stable_identity('synthetic-0')))
        _,values=node_api.circuit_metrics(fixture()['/all_circuits_combined'],1000)
        sample=HealthSample(server_id=server.id,circuit_id='synthetic-0',observed_at=at,inventory_digest=node_api.stable_identity('synthetic-0'),metrics=values['synthetic-0'],evidence_kind='fixture');db.add(sample);db.flush()
        def draft():return spec(ids,at).model_copy(update={'purpose':'degradation','body':campaigns.DEGRADATION})
        p=campaigns.create(db,draft(),ids['user'],at=at)
        assert p.snapshot['audience'][0]['reason']=='degradation_evidence_unavailable'
        # Mock provenance in this isolated synthetic DB only to test the native
        # guard. This is not a native device observation or compatibility claim.
        sample.evidence_kind='native_read';db.flush()
        p2=campaigns.create(db,draft(),ids['user'],at=at)
        assert p2.snapshot['audience'][0]['state']=='eligible'
        assert p2.snapshot['audience'][0]['evidence'][0]['source']=='libreqos'
        assert 'synthetic-0' not in str(p2.snapshot['audience'][0]['evidence'])
        server.status='error';db.flush()
        with pytest.raises(ValueError):ns.approve(db,p2.id,ids['user'],now=at,expected_fingerprint=p2.fingerprint)
        assert not db.scalar(select(NotificationDelivery.id).where(NotificationDelivery.plan_id==p2.id))
        server.status='connected';sample.observed_at=at-timedelta(seconds=301);db.flush()
        assert campaigns.create(db,draft(),ids['user'],at=at).snapshot['audience'][0]['reason']=='degradation_evidence_unavailable'
        sample.observed_at=at;sample.metrics={'qoo':{'down':0,'up':100},'throughput_mbps':{'down':0,'up':0}};db.flush()
        assert campaigns.create(db,draft(),ids['user'],at=at).snapshot['audience'][0]['reason']=='degradation_evidence_unavailable'

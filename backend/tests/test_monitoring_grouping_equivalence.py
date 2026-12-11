"""Differential against the exact pre-140B grouping; not timing acceptance."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import random
import pytest
from app.services import monitoring_alerts as alerts


def accepted_group(db, rows):
    unique = {}
    for row in reversed(rows):
        for point in alerts.read_vectors(db, row):
            unique[(point['series'], point['at'])] = point
    grouped = defaultdict(list)
    for (_, at), point in sorted(unique.items(), key=lambda item: item[0][1]):
        grouped[point['series']].append(point)
    return grouped


@pytest.mark.parametrize('seed', range(100))
def test_full_history_identity_order_and_duplicate_policy(monkeypatch, seed):
    rng = random.Random(seed)
    at = datetime(2026,12,11,tzinfo=timezone.utc)
    rows = [SimpleNamespace(points=[{'series':rng.choice(['radio','network','microwave:1','microwave']),
        'at':at+timedelta(seconds=rng.randrange(12)), 'source_id':i,
        'metrics':{'uptime':rng.choice([None,0,i]),'signal':rng.choice([None,-90,-60])},
        'context':rng.randrange(4)} for _ in range(rng.randrange(4))]) for i in range(100)]
    rng.shuffle(rows)
    monkeypatch.setattr(alerts,'read_vectors',lambda db,row:row.points)
    old=accepted_group(None,rows)
    new=alerts.group_history(None,rows)
    assert list(new.items())==list(old.items())
    assert all(a is b for key in old for a,b in zip(old[key],new[key]))


def test_empty_history_does_not_create_status(monkeypatch):
    monkeypatch.setattr(alerts,'read_vectors',lambda db,row:[])
    assert alerts.group_history(None,[object()])=={}

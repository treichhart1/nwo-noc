"""Set-based synthetic diagnostic history; never available to acceptance/prod paths."""

import re
from datetime import timedelta
from sqlalchemy import select, text
from app.models.entities import (
    TelemetrySample,
    MonitoringReceipt,
    MonitoringJob,
    Device,
)
from app.services.monitoring_collectors import synthetic, stage


def seed(factory, depth, base):
    if depth == 0:
        return
    with factory() as db:
        schema = (
            db.get_bind()
            .get_execution_options()
            .get("schema_translate_map", {})
            .get(None)
        )
        if not schema or not re.fullmatch(r"noc92_bench_[0-9a-f]{12}", schema):
            raise ValueError("Owned synthetic diagnostic schema required")
        for job in db.scalars(select(MonitoringJob).order_by(MonitoringJob.device_id)):
            row = stage(
                db,
                db.get(Device, job.device_id),
                synthetic(db, job, base - timedelta(seconds=30)),
            )
            db.add(
                MonitoringReceipt(
                    job_key=job.key,
                    slot_at=row.sampled_at,
                    sample_id=row.id,
                    accepted_at=base,
                    replayed=False,
                )
            )
        db.commit()
    # Only repeat validated fixtures. Time changes are applied to both observation
    # and receipt timestamps. Raw measurements/context remain the declared steady
    # synthetic fixture. No raw production history is read or rewritten.
    raw = "t.raw_data::jsonb"
    for key in ("rf_radio_v2", "rf_microwave_v1", "rf_observation_v1"):
        raw = f"CASE WHEN t.raw_data::jsonb ? '{key}' THEN jsonb_set(jsonb_set(t.raw_data::jsonb, '{{{key},observed_at}}',to_jsonb(at)), '{{{key},received_at}}',to_jsonb(at),false) ELSE ({raw}) END"
    columns = values = projection = ""  # Legacy rows are deliberately unprojected.
    for first in range(2, depth + 1, 10):
        with factory() as db:
            db.execute(
                text(f'''WITH source AS (
              SELECT t.*,CAST(:base AS timestamptz)-g.n*interval '30 seconds' AS at
              FROM "{schema}".telemetry_samples t CROSS JOIN generate_series(CAST(:first AS integer),CAST(:last AS integer)) g(n)
              WHERE t.sampled_at=CAST(:template AS timestamptz)), facts AS (
              SELECT t.device_id,t.at,CAST(({raw}) AS json) AS new_raw {projection} FROM source t), inserted AS (
              INSERT INTO "{schema}".telemetry_samples(device_id,sampled_at,raw_data{columns})
              SELECT device_id,at,new_raw{values} FROM facts RETURNING id,device_id,sampled_at)
              INSERT INTO "{schema}".monitoring_receipts(job_key,slot_at,sample_id,accepted_at,replayed)
              SELECT 'synthetic:'||device_id::text,sampled_at,id,sampled_at,false FROM inserted'''),
                {
                    "base": base,
                    "template": base - timedelta(seconds=30),
                    "first": first,
                    "last": min(depth, first + 9),
                },
            )
            db.commit()

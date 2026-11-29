"""Private licensed FCC preparation; historical migrations preserved."""

from alembic import op

revision = "0037_fcc_bdc"
down_revision = "0036_mikrotik_cellular"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "\nCREATE TABLE bdc_census_tracts (\n\tcode VARCHAR(11) NOT NULL, \n\tvintage VARCHAR(4) NOT NULL, \n\tsource_reference VARCHAR(500) NOT NULL, \n\tsynthetic BOOLEAN NOT NULL, \n\tPRIMARY KEY (code)\n)\n\n"
    )
    op.execute(
        "\nCREATE TABLE bdc_regulations (\n\tversion VARCHAR(80) NOT NULL, \n\tfacts JSON NOT NULL, \n\tdigest VARCHAR(64) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (version)\n)\n\n"
    )
    op.execute(
        "\nCREATE TABLE bdc_companies (\n\tid SERIAL NOT NULL, \n\twrapped_key TEXT NOT NULL, \n\tpii_ciphertext TEXT NOT NULL, \n\tcreated_by INTEGER NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(created_by) REFERENCES users (id)\n)\n\n"
    )
    op.execute(
        "\nCREATE TABLE bdc_fabric_versions (\n\tid SERIAL NOT NULL, \n\tversion VARCHAR(100) NOT NULL, \n\tas_of DATE NOT NULL, \n\tlicense_reference VARCHAR(160) NOT NULL, \n\tsource_reference VARCHAR(500) NOT NULL, \n\tretention_until DATE NOT NULL, \n\tcounties JSON NOT NULL, \n\tsynthetic BOOLEAN NOT NULL, \n\texports_authorized BOOLEAN NOT NULL, \n\tcomplete BOOLEAN NOT NULL, \n\tfrozen BOOLEAN NOT NULL, \n\tcreated_by INTEGER NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tUNIQUE (version), \n\tFOREIGN KEY(created_by) REFERENCES users (id)\n)\n\n"
    )
    op.execute(
        "\nCREATE TABLE bdc_fabric_locations (\n\tid SERIAL NOT NULL, \n\tfabric_id INTEGER NOT NULL, \n\tlocation_id VARCHAR(10) NOT NULL, \n\taddress_key VARCHAR(64) NOT NULL, \n\tlatitude FLOAT NOT NULL, \n\tlongitude FLOAT NOT NULL, \n\tcounty VARCHAR(5) NOT NULL, \n\twrapped_key TEXT NOT NULL, \n\tpii_ciphertext TEXT NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_bdc_location_version UNIQUE (fabric_id, location_id), \n\tFOREIGN KEY(fabric_id) REFERENCES bdc_fabric_versions (id)\n)\n\n"
    )
    op.execute(
        "CREATE INDEX ix_bdc_fabric_locations_fabric_id ON bdc_fabric_locations (fabric_id)"
    )
    op.execute(
        "CREATE INDEX ix_bdc_fabric_locations_county ON bdc_fabric_locations (county)"
    )
    op.execute(
        "CREATE INDEX ix_bdc_address_key ON bdc_fabric_locations (fabric_id, address_key)"
    )
    op.execute(
        "CREATE INDEX ix_bdc_location_bounds ON bdc_fabric_locations (fabric_id, longitude, latitude)"
    )
    op.execute(
        "\nCREATE TABLE bdc_periods (\n\tid SERIAL NOT NULL, \n\tas_of DATE NOT NULL, \n\trevision_number INTEGER NOT NULL, \n\tformat VARCHAR(12) NOT NULL, \n\tcompany_id INTEGER NOT NULL, \n\tfabric_id INTEGER NOT NULL, \n\tspec_version VARCHAR(80) NOT NULL, \n\tspec_review JSON NOT NULL, \n\tdeadline DATE NOT NULL, \n\tdeadline_source VARCHAR(500) NOT NULL, \n\tstate VARCHAR(20) NOT NULL, \n\trevision INTEGER NOT NULL, \n\tprevious_id INTEGER, \n\tcreated_by INTEGER NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_bdc_period_revision UNIQUE (as_of, revision_number), \n\tCONSTRAINT ck_bdc_reporting_format CHECK (format IN ('locations','polygons')), \n\tFOREIGN KEY(company_id) REFERENCES bdc_companies (id), \n\tFOREIGN KEY(fabric_id) REFERENCES bdc_fabric_versions (id), \n\tFOREIGN KEY(spec_version) REFERENCES bdc_regulations (version), \n\tFOREIGN KEY(previous_id) REFERENCES bdc_periods (id), \n\tFOREIGN KEY(created_by) REFERENCES users (id)\n)\n\n"
    )
    op.execute(
        "\nCREATE TABLE bdc_availability (\n\tid SERIAL NOT NULL, \n\tperiod_id INTEGER NOT NULL, \n\tclaim_key VARCHAR(64) NOT NULL, \n\tlocation_id INTEGER, \n\ttechnology INTEGER NOT NULL, \n\tattributes JSON NOT NULL, \n\tgeometry JSON, \n\tevidence JSON NOT NULL, \n\tapproved_by INTEGER NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_bdc_availability_claim UNIQUE (period_id, claim_key), \n\tFOREIGN KEY(period_id) REFERENCES bdc_periods (id), \n\tFOREIGN KEY(location_id) REFERENCES bdc_fabric_locations (id), \n\tFOREIGN KEY(approved_by) REFERENCES users (id)\n)\n\n"
    )
    op.execute(
        "CREATE INDEX ix_bdc_availability_period_id ON bdc_availability (period_id)"
    )
    op.execute(
        "\nCREATE TABLE bdc_challenges (\n\tid SERIAL NOT NULL, \n\texternal_reference VARCHAR(120) NOT NULL, \n\tkind VARCHAR(20) NOT NULL, \n\tlocation_id INTEGER, \n\tconfirmed_notification DATE, \n\tdeadline DATE, \n\trule_reference VARCHAR(500) NOT NULL, \n\trevision INTEGER NOT NULL, \n\twrapped_key TEXT NOT NULL, \n\tpii_ciphertext TEXT NOT NULL, \n\tstate VARCHAR(30) NOT NULL, \n\tcreated_by INTEGER NOT NULL, \n\tPRIMARY KEY (id), \n\tUNIQUE (external_reference), \n\tFOREIGN KEY(location_id) REFERENCES bdc_fabric_locations (id), \n\tFOREIGN KEY(created_by) REFERENCES users (id)\n)\n\n"
    )
    op.execute(
        "\nCREATE TABLE bdc_engineering (\n\tid SERIAL NOT NULL, \n\tperiod_id INTEGER NOT NULL, \n\ttechnology INTEGER NOT NULL, \n\tpayload JSON NOT NULL, \n\tdocument_ids JSON NOT NULL, \n\tapproved_by INTEGER NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_bdc_support_technology UNIQUE (period_id, technology), \n\tFOREIGN KEY(period_id) REFERENCES bdc_periods (id), \n\tFOREIGN KEY(approved_by) REFERENCES users (id)\n)\n\n"
    )
    op.execute(
        "CREATE INDEX ix_bdc_engineering_period_id ON bdc_engineering (period_id)"
    )
    op.execute(
        "\nCREATE TABLE bdc_events (\n\tid SERIAL NOT NULL, \n\tperiod_id INTEGER, \n\toperation_key VARCHAR(36) NOT NULL, \n\trequest_digest VARCHAR(64) NOT NULL, \n\taction VARCHAR(60) NOT NULL, \n\tresult JSON NOT NULL, \n\tactor_id INTEGER NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(period_id) REFERENCES bdc_periods (id), \n\tUNIQUE (operation_key), \n\tFOREIGN KEY(actor_id) REFERENCES users (id)\n)\n\n"
    )
    op.execute("CREATE INDEX ix_bdc_events_period_id ON bdc_events (period_id)")
    op.execute(
        "\nCREATE TABLE bdc_snapshots (\n\tid SERIAL NOT NULL, \n\tperiod_id INTEGER NOT NULL, \n\tdigest VARCHAR(64) NOT NULL, \n\twrapped_key TEXT NOT NULL, \n\tpii_ciphertext TEXT NOT NULL, \n\tapproved_by INTEGER NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tUNIQUE (period_id), \n\tFOREIGN KEY(period_id) REFERENCES bdc_periods (id), \n\tFOREIGN KEY(approved_by) REFERENCES users (id)\n)\n\n"
    )
    op.execute(
        "\nCREATE TABLE bdc_service_matches (\n\tid SERIAL NOT NULL, \n\tfabric_id INTEGER NOT NULL, \n\tservice_id INTEGER NOT NULL, \n\tlocation_id INTEGER NOT NULL, \n\tconfidence VARCHAR(30) NOT NULL, \n\tevidence VARCHAR(500) NOT NULL, \n\tapproved_by INTEGER NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_bdc_match_service UNIQUE (fabric_id, service_id), \n\tFOREIGN KEY(fabric_id) REFERENCES bdc_fabric_versions (id), \n\tFOREIGN KEY(service_id) REFERENCES customer_services (id), \n\tFOREIGN KEY(location_id) REFERENCES bdc_fabric_locations (id), \n\tFOREIGN KEY(approved_by) REFERENCES users (id)\n)\n\n"
    )
    op.execute(
        "\nCREATE TABLE bdc_subscriptions (\n\tid SERIAL NOT NULL, \n\tperiod_id INTEGER NOT NULL, \n\tconnection_key VARCHAR(64) NOT NULL, \n\tservice_id INTEGER, \n\ttract VARCHAR(11) NOT NULL, \n\ttechnology INTEGER NOT NULL, \n\tdown VARCHAR(30) NOT NULL, \n\tup VARCHAR(30) NOT NULL, \n\tconsumer BOOLEAN NOT NULL, \n\tincluded BOOLEAN NOT NULL, \n\tsource_reference VARCHAR(160) NOT NULL, \n\tapproved_by INTEGER NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_bdc_subscription UNIQUE (period_id, connection_key), \n\tFOREIGN KEY(period_id) REFERENCES bdc_periods (id), \n\tFOREIGN KEY(service_id) REFERENCES customer_services (id), \n\tFOREIGN KEY(tract) REFERENCES bdc_census_tracts (code), \n\tFOREIGN KEY(approved_by) REFERENCES users (id)\n)\n\n"
    )
    op.execute(
        "CREATE INDEX ix_bdc_sub_group ON bdc_subscriptions (period_id, tract, technology)"
    )
    op.execute(
        """
CREATE FUNCTION bdc_immutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
 RAISE EXCEPTION 'Immutable BDC history; create a reviewed revision'; END $$;
CREATE TRIGGER bdc_snapshot_immutable BEFORE UPDATE OR DELETE ON bdc_snapshots FOR EACH ROW EXECUTE FUNCTION bdc_immutable();
CREATE TRIGGER bdc_regulation_immutable BEFORE UPDATE OR DELETE ON bdc_regulations FOR EACH ROW EXECUTE FUNCTION bdc_immutable();
CREATE TRIGGER bdc_event_immutable BEFORE UPDATE OR DELETE ON bdc_events FOR EACH ROW EXECUTE FUNCTION bdc_immutable();
CREATE TRIGGER bdc_company_immutable BEFORE UPDATE OR DELETE ON bdc_companies FOR EACH ROW EXECUTE FUNCTION bdc_immutable();
CREATE FUNCTION bdc_version_frozen() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
 IF OLD.frozen THEN RAISE EXCEPTION 'Immutable referenced Fabric metadata'; END IF;
 IF TG_OP='DELETE' THEN RETURN OLD; END IF; RETURN NEW; END $$;
CREATE TRIGGER bdc_version_frozen BEFORE UPDATE OR DELETE ON bdc_fabric_versions FOR EACH ROW EXECUTE FUNCTION bdc_version_frozen();
CREATE FUNCTION bdc_draft_only() RETURNS trigger LANGUAGE plpgsql AS $$ DECLARE pid integer; BEGIN
 IF TG_OP='DELETE' THEN pid=OLD.period_id; ELSE pid=NEW.period_id; END IF;
 IF EXISTS(SELECT1 FROM bdc_periods WHERE id=pid AND state='frozen') THEN RAISE EXCEPTION 'Frozen BDC filing'; END IF;
 IF TG_OP='UPDATE' AND EXISTS(SELECT1 FROM bdc_periods WHERE id=OLD.period_id AND state='frozen') THEN RAISE EXCEPTION 'Frozen BDC filing'; END IF;
 IF TG_OP='DELETE' THEN RETURN OLD; END IF; RETURN NEW; END $$;
CREATE TRIGGER bdc_claim_draft BEFORE INSERT OR UPDATE OR DELETE ON bdc_availability FOR EACH ROW EXECUTE FUNCTION bdc_draft_only();
CREATE TRIGGER bdc_sub_draft BEFORE INSERT OR UPDATE OR DELETE ON bdc_subscriptions FOR EACH ROW EXECUTE FUNCTION bdc_draft_only();
CREATE TRIGGER bdc_support_draft BEFORE INSERT OR UPDATE OR DELETE ON bdc_engineering FOR EACH ROW EXECUTE FUNCTION bdc_draft_only();
CREATE FUNCTION bdc_frozen_period() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
 IF OLD.state='frozen' THEN RAISE EXCEPTION 'Immutable BDC period'; END IF;
 IF TG_OP='DELETE' THEN RETURN OLD; END IF; RETURN NEW; END $$;
CREATE TRIGGER bdc_period_frozen BEFORE UPDATE OR DELETE ON bdc_periods FOR EACH ROW EXECUTE FUNCTION bdc_frozen_period();
CREATE FUNCTION bdc_fabric_guard() RETURNS trigger LANGUAGE plpgsql AS $$ DECLARE fid integer; BEGIN
 IF TG_OP='DELETE' THEN fid=OLD.fabric_id; ELSE fid=NEW.fabric_id; END IF;
 IF EXISTS(SELECT1 FROM bdc_fabric_versions WHERE id=fid AND frozen=true) THEN RAISE EXCEPTION 'Immutable used Fabric version'; END IF;
 IF TG_OP='UPDATE' AND EXISTS(SELECT1 FROM bdc_fabric_versions WHERE id=OLD.fabric_id AND frozen=true) THEN RAISE EXCEPTION 'Immutable used Fabric version'; END IF;
 IF TG_OP='DELETE' THEN RETURN OLD; END IF; RETURN NEW; END $$;
CREATE TRIGGER bdc_fabric_location_frozen BEFORE INSERT OR UPDATE OR DELETE ON bdc_fabric_locations FOR EACH ROW EXECUTE FUNCTION bdc_fabric_guard();
""".replace("SELECT1", "SELECT 1")
    )


def downgrade():
    raise RuntimeError(
        "BDC history is append-only; use documented backup recovery, never automatic downgrade"
    )

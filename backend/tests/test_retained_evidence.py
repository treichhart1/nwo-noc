"""Old CI evidence must stay usable, unchanged, after GitHub deletes the originals."""
import json
from pathlib import Path
import re
import shutil
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/release"))
from reconcile_evidence import inspect_archive
from retained_evidence import RETAINED, retained

MANIFEST = json.loads((RETAINED / "MANIFEST.json").read_text())["artifacts"]


@pytest.mark.parametrize("row", MANIFEST, ids=lambda r: str(r["id"]))
def test_every_copy_is_complete_and_readable(tmp_path, row):
    output = tmp_path / "copy.zip"
    assert retained(row["id"], output) == row
    assert inspect_archive(output, row)["archive_digest_verified"]
    with pytest.raises(FileExistsError):
        retained(row["id"], output)


def test_manifest_agrees_with_the_hashes_recorded_earlier():
    recorded = {r["id"]: r for r in MANIFEST}
    ledger = json.loads((ROOT / "docs/release/NOC-120/NOC-119-EVIDENCE.json").read_text())["artifacts"]
    for item in ledger:
        assert all(recorded[item["id"]][k] == item[k] for k in ("name", "size_in_bytes", "sha256"))
    assert recorded[15450265206]["sha256"] in (ROOT / "docs/release/NOC-138/README.md").read_text()
    assert recorded[15220008578]["sha256"] in (ROOT / ".github/workflows/ci.yml").read_text()
    assert len(recorded) == len(ledger) + 2


def test_changed_missing_or_unknown_copy_is_refused(tmp_path):
    row = min(MANIFEST, key=lambda r: r["size_in_bytes"])
    folder = tmp_path / "retained"
    folder.mkdir()
    shutil.copy(RETAINED / "MANIFEST.json", folder)
    with pytest.raises(ValueError, match="missing"):
        retained(row["id"], tmp_path / "a", directory=folder)
    raw = bytearray((RETAINED / f"{row['id']}.zip").read_bytes())
    raw[-1] ^= 1
    (folder / f"{row['id']}.zip").write_bytes(raw)
    with pytest.raises(ValueError, match="mismatch"):
        retained(row["id"], tmp_path / "a", directory=folder)
    with pytest.raises(ValueError, match="manifest"):
        retained(1, tmp_path / "a", directory=folder)
    assert not (tmp_path / "a").exists()


def test_ci_no_longer_depends_on_expiring_downloads():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text()
    assert "download_evidence.py" not in workflow
    assert not re.search(r"actions/artifacts/\d+", workflow)

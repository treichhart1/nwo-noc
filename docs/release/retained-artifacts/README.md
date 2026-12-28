# Retained CI artifacts

Exact copies of seven GitHub artifacts that CI compares new results against. GitHub deletes the originals between 2027-02-21 and 2027-03-01.

- `MANIFEST.json` records the number, name, size, SHA-256, workflow run and source commit of each.
- `scripts/release/retained_evidence.py` is the reader. It refuses a missing, changed or unknown file.
- `backend/tests/test_retained_evidence.py` checks every copy against the hashes recorded earlier in NOC-120, NOC-138 and the workflow.

They are historical evidence, including one failed performance run. Never edit, replace or delete them.

"""The weekly refresh (DESIGN §10 step 6d): a registry that fails keeps its last good data, a collapsed download
doesn't reach the site, each source's date is its last complete download, and the hosted search pack is checked."""

import hashlib
import json
import sqlite3
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

import ingest.__main__ as ingest_main
from index.build import data_fetched_at
from ingest import common
from pages import hosted


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "trials.db"
    monkeypatch.setattr(ingest_main, "DB_PATH", path)
    conn = common.connect(path)
    conn.executemany("INSERT INTO trials(trial_id,sources,status_tag,record_json) VALUES (?,?,?,?)",
                     [(f"T{i}", "[]", "recruiting" if i < 6 else "closed", "{}") for i in range(10)])
    conn.commit()
    return path


def _fake_sources(monkeypatch, ctgov_ok=True, ctis_ok=True, keep=10):
    def fetcher(name, ok):
        def fetch(conn, personal_data=True):
            if not ok:
                raise RuntimeError(f"{name}: 403 Forbidden")
            common.record_success(conn, name)
        return fetch

    def merge(conn):  # keep the first `keep` trials
        conn.execute("DELETE FROM trials WHERE CAST(substr(trial_id, 2) AS INTEGER) >= ?", (keep,))
        conn.commit()

    monkeypatch.setattr(ingest_main.fetch_ctgov, "fetch", fetcher("ctgov", ctgov_ok))
    monkeypatch.setattr(ingest_main.fetch_ctis, "fetch", fetcher("ctis", ctis_ok))
    monkeypatch.setattr(ingest_main.merge, "build", merge)


def test_failed_source_keeps_its_data_with_keep_going(db, monkeypatch, capsys):
    _fake_sources(monkeypatch, ctis_ok=False)
    with pytest.raises(RuntimeError):
        ingest_main.main([])
    ingest_main.main(["--keep-going"])
    assert "::warning::[ctis]" in capsys.readouterr().out
    log = dict(sqlite3.connect(db).execute("SELECT source, last_success FROM fetch_log"))
    assert set(log) == {"ctgov"}  # CTIS keeps its old date


def test_every_source_failing_fails(db, monkeypatch):
    _fake_sources(monkeypatch, ctgov_ok=False, ctis_ok=False)
    with pytest.raises(SystemExit, match="every download failed"):
        ingest_main.main(["--keep-going"])


def test_collapsed_download_is_refused(db, monkeypatch):
    _fake_sources(monkeypatch, keep=5)  # 10 → 5 trials, 6 → 5 open
    with pytest.raises(SystemExit, match="all trials dropped"):
        ingest_main.main(["--min-ratio", "0.8"])
    _fake_sources(monkeypatch, keep=9)  # 9 of 10, 6 of 6 open: fine
    ingest_main.main(["--min-ratio", "0.8"])


def test_source_dates_are_the_last_complete_download(tmp_path):
    conn = common.connect(tmp_path / "t.db")
    conn.execute("INSERT INTO raw_ctis VALUES ('X', '', x'00', '2026-11-01T00:00:00')")
    conn.execute("INSERT INTO raw_ctgov VALUES ('N', '', x'00', '2026-11-02T00:00:00')")
    assert data_fetched_at(conn) == {"ctgov": "2026-11-02T00:00:00", "ctis": "2026-11-01T00:00:00"}
    common.record_success(conn, "ctis")  # nothing changed, but the download was complete
    assert data_fetched_at(conn)["ctis"] > "2026-11-29"


# --- the hosted search pack ---------------------------------------------------------------------

class _Hub(SimpleHTTPRequestHandler):
    """Serves files like Hugging Face: a HEAD on a large file is a redirect with its size and SHA-256."""
    large: dict = {}

    def do_HEAD(self):
        meta = self.large.get(self.path.lstrip("/"))
        if meta is None:
            return super().do_HEAD()
        self.send_response(302)
        self.send_header("Location", "https://cdn.invalid/x")
        self.send_header("X-Linked-Size", str(meta[0]))
        self.send_header("X-Linked-Etag", f'"{meta[1]}"')
        self.end_headers()

    def log_message(self, *args):
        pass


def test_hosted_check(tmp_path, monkeypatch):
    files = {"m/small.json": b'{"a": 1}', "m/onnx/big.onnx": b"x" * 5000}
    for p, b in files.items():
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / p).write_bytes(b)
    manifest = {"files": [{"path": p, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()} for p, b in files.items()]}
    monkeypatch.setattr(hosted, "SMALL", 1000)
    _Hub.large = {"m/onnx/big.onnx": (5000, manifest["files"][1]["sha256"])}
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Hub, directory=str(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}/"
    try:
        assert hosted.check(manifest, base, log=lambda *_: None) == []
        assert hosted.check(manifest, base, full=True, log=lambda *_: None) == []
        assert "no hosted base_url" in hosted.check(manifest)[0]
        (tmp_path / "m/small.json").write_bytes(b'{"a": 2}')  # changed
        _Hub.large = {"m/onnx/big.onnx": (5000, "0" * 64)}   # served with another hash
        problems = hosted.check(manifest, base, log=lambda *_: None)
        assert [p.split(":")[0] for p in problems] == ["m/small.json", "m/onnx/big.onnx"]
    finally:
        server.shutdown()


def test_publish_card_names_both_licenses():
    pytest.importorskip("pages.publish_pack")
    from pages import publish_pack
    fill = {"translator": "T/t", "encoder": "E/e", "translator_rev": "1", "encoder_rev": "2", "source": "S"}
    card = publish_pack.CARD.format(**fill)
    assert card.startswith("---\nlicense: other") and "CC-BY-4.0" in card and "Public domain" in card
    assert "CC-BY-4.0" in publish_pack.LICENSES.format(**fill)


# --- personal data (ingest/privacy.py) -----------------------------------------------------------

CTIS_RECORD = {"ctNumber": "2024-1", "authorizedApplication": {
    "authorizedPartI": {
        "trialDetails": {"trialInformation": {"individualParticipantData": {
            "planDescription": "Requests to m.pap@hospital.example within 1 year."}}},
        "sponsors": [{
            "organisation": {"name": "University of Crete"},
            "publicContacts": [{"functionalName": "Maria Papadopoulou", "telephone": "+30 691 234 5678",
                                "functionalEmailAddress": "m.pap@hospital.example"}],
            "scientificContacts": [{"functionalName": "Trial desk", "functionalEmailAddress": "trials@uoc.example"}],
            "thirdParties": [{"organisationAddress": {"name": "CRO Ltd", "email": "cro@cro.example", "phone": "+30 1"}}]}]},
    "authorizedPartsII": [{"trialSites": [{
        "organisationAddressInfo": {"organisation": {"name": "General Hospital"}, "email": "m.pap@hospital.example",
                                    "phone": "+30 691 234 5678", "address": {"city": "Heraklion"}},
        "personInfo": {"firstName": "Maria", "lastName": "Papadopoulou", "email": "m.pap@hospital.example",
                       "telephone": "+30 691 234 5678"}}]}]}}
CTGOV_RECORD = {"protocolSection": {
    "contactsLocationsModule": {
        "centralContacts": [{"name": "Dr Nikos Ioannou", "email": "n.ioannou@uni.example", "role": "CONTACT"}],
        "overallOfficials": [{"name": "Prof Eleni K", "role": "PRINCIPAL_INVESTIGATOR"}],
        "locations": [{"facility": "Attikon", "city": "Athens", "country": "Greece",
                       "contacts": [{"name": "Dr A B", "phone": "+30 3"}]}]},
    "sponsorCollaboratorsModule": {"responsibleParty": {"investigatorFullName": "Kostas M",
                                                        "investigatorTitle": "MD", "investigatorAffiliation": "Uni"}}}}
PEOPLE = ["Maria", "Papadopoulou", "m.pap@", "691 234", "Ioannou", "Eleni", "Dr A B", "Kostas", "@"]


def test_scrub_removes_every_contact_detail_and_keeps_the_trial():
    from ingest import privacy
    ctis, ctgov = json.dumps(privacy.scrub_ctis(CTIS_RECORD)), json.dumps(privacy.scrub_ctgov(CTGOV_RECORD))
    assert not [w for w in PEOPLE if w in ctis + ctgov]
    assert all(w in ctis for w in ("University of Crete", "General Hospital", "Heraklion", "CRO Ltd",
                                   "Requests to [email removed] within 1 year."))
    assert "Attikon" in ctgov and "investigatorAffiliation" in ctgov
    assert "personInfo" in json.dumps(CTIS_RECORD)  # the original isn't changed


def test_scrub_stored_and_check(tmp_path):
    from ingest import privacy
    conn = common.connect(tmp_path / "t.db")
    conn.execute("INSERT INTO raw_ctis VALUES ('2024-1', '', ?, 'now')", (common.compress(json.dumps(CTIS_RECORD)),))
    conn.execute("INSERT INTO raw_ctgov VALUES ('NCT1', '', ?, 'now')", (common.compress(json.dumps(CTGOV_RECORD)),))
    conn.execute("INSERT INTO trials VALUES ('T', NULL, NULL, '[]', 'recruiting', ?)",
                 (json.dumps({"contacts": [{"name": "Dr N", "email": "n@uni.example"}]}),))
    conn.commit()
    assert len(privacy.personal_data_left(conn)) >= 3
    assert privacy.scrub_stored(conn) == 2
    assert {f.split(":")[0] for f in privacy.personal_data_left(conn)} == {"trials T"}  # merge rebuilds that table
    conn.execute("DELETE FROM trials")
    conn.commit()
    conn.execute("VACUUM")
    assert privacy.personal_data_left(conn) == []
    rows = conn.execute("SELECT json_z FROM raw_ctis UNION ALL SELECT json_z FROM raw_ctgov")
    assert not [w for (z,) in rows for w in PEOPLE if w in common.decompress(z)]


def test_public_site_records_have_no_contact_details():
    from pages.build import public_trials
    t = {"trial_id": "X", "sites_gr": [{"name": "Attikon", "city": "Athens", "contact_name": "Dr A B",
                                        "contact_phone": "+30 3", "contact_email": "a@b.example"}],
         "contacts": [{"name": "Trial desk", "email": "trials@sponsor.example"}]}
    (out,) = public_trials([t])
    assert out["sites_gr"] == [{"name": "Attikon", "city": "Athens"}] and out["contacts"] == []
    assert t["contacts"]  # the input isn't changed

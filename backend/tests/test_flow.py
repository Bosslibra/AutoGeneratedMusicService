"""End-to-end: artist -> batch -> pipeline -> review -> release -> artwork -> export (demo provider)."""
import io
import zipfile

from PIL import Image

from app import worker
from app.db import SessionLocal
from app.models import Track
from app.providers import demo
from app.providers.base import ProviderError


def _png(size=3000):
    buf = io.BytesIO()
    Image.new("RGB", (size, size), (30, 40, 60)).save(buf, "PNG", compress_level=1)
    return buf.getvalue()


def _run_batch(client, artist, n=2):
    r = client.post(f"/api/artists/{artist['id']}/generate", json={"quantity": n})
    assert r.status_code == 201, r.text
    worker.run_pending()
    return r.json()["id"]


def _tracks(client, batch_id):
    return client.get(f"/api/tracks?batch_id={batch_id}").json()


def test_full_flow(client, artist):
    batch_id = _run_batch(client, artist, 2)
    tracks = _tracks(client, batch_id)
    assert len(tracks) == 2
    for t in tracks:
        assert t["status"] == "awaiting_review", t
        assert t["title"] and t["qc"]["passed"] and t["qc"]["master_metrics"]
        assert t["history"] and t["prompt"]
    assert next(b for b in client.get("/api/batches").json() if b["id"] == batch_id)["status"] == "done"

    audio = client.get(f"/api/tracks/{tracks[0]['id']}/audio")
    assert audio.status_code == 200 and len(audio.content) > 1000

    for t in tracks:
        assert client.post(f"/api/tracks/{t['id']}/approve").status_code == 200
    rels = [r for r in client.get("/api/releases").json() if r["artist_id"] == artist["id"]]
    assert len(rels) == 1 and len(rels[0]["tracks"]) == 2
    rel = rels[0]
    assert not rel["validation"]["ok"]  # artwork missing
    assert client.post(f"/api/releases/{rel['id']}/export").status_code == 400

    small = client.post(f"/api/releases/{rel['id']}/artwork", files={"file": ("a.png", _png(500), "image/png")})
    assert small.status_code == 200 and not small.json()["validation"]["ok"]  # below the 1000 px floor
    bad = client.post(f"/api/releases/{rel['id']}/artwork", files={"file": ("a.png", b"not an image", "image/png")})
    assert bad.status_code == 400
    # non-square, below the 3000 px target: auto-cropped to a square, accepted with a warning
    wide = io.BytesIO()
    Image.new("RGB", (1500, 1200), (200, 10, 10)).save(wide, "PNG")
    cropped = client.post(f"/api/releases/{rel['id']}/artwork", files={"file": ("w.png", wide.getvalue(), "image/png")}).json()
    assert cropped["artwork"]["cropped"] and cropped["artwork"]["width"] == cropped["artwork"]["height"] == 1200
    assert cropped["validation"]["ok"] and any("ingrandito" in w for w in cropped["validation"]["warnings"])

    ok = client.post(f"/api/releases/{rel['id']}/artwork", files={"file": ("a.png", _png(), "image/png")})
    assert ok.json()["validation"]["ok"], ok.json()["validation"]

    ex = client.post(f"/api/releases/{rel['id']}/export")
    assert ex.status_code == 200 and ex.json()["status"] == "exported"
    dl = client.get(f"/api/releases/{rel['id']}/download")
    names = zipfile.ZipFile(io.BytesIO(dl.content)).namelist()
    assert any(n.startswith("audio/01") and n.endswith(".wav") for n in names)
    assert {"metadata/tracks.csv", "metadata/release.json", "tracklist.txt", "RELEASE_INFO.md"} <= set(names)
    assert any(n.startswith("artwork/cover") for n in names)

    yt = client.post(f"/api/releases/{rel['id']}/youtube")
    assert yt.status_code == 200, yt.text
    z = zipfile.ZipFile(io.BytesIO(yt.content))
    videos = [n for n in z.namelist() if n.endswith(".mp4")]
    assert len(videos) == 3  # 2 tracks + full release
    assert "youtube/YOUTUBE.md" in z.namelist()
    text = z.read("youtube/YOUTUBE.md").decode()
    assert "(full release)" in text and "0:00" in text and rel["title"] in text
    full = next(n for n in videos if "full release" in n)
    import json, subprocess, tempfile
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
        f.write(z.read(full))
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", f.name], capture_output=True).stdout)
    kinds = {s["codec_type"] for s in probe["streams"]}
    assert kinds == {"video", "audio"}
    assert 70 < float(probe["format"]["duration"]) < 80  # 2 x 40 s minus 2 s crossfade

    b2 = _run_batch(client, artist, 1)
    client.post(f"/api/tracks/{_tracks(client, b2)[0]['id']}/approve")
    rels = [r for r in client.get("/api/releases").json() if r["artist_id"] == artist["id"]]
    assert sorted(r["status"] for r in rels) == ["draft", "exported"]


def test_small_artwork_is_enlarged_on_export(client, artist):
    b = _run_batch(client, artist, 1)
    t = _tracks(client, b)[0]
    client.post(f"/api/tracks/{t['id']}/approve")
    rel = next(r for r in client.get("/api/releases").json() if r["artist_id"] == artist["id"])
    buf = io.BytesIO()
    Image.new("RGB", (1200, 1200), (20, 80, 120)).save(buf, "PNG")
    up = client.post(f"/api/releases/{rel['id']}/artwork", files={"file": ("a.png", buf.getvalue(), "image/png")})
    assert up.json()["validation"]["ok"] and not up.json()["artwork"]["cropped"]
    assert client.post(f"/api/releases/{rel['id']}/export").status_code == 200
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/releases/{rel['id']}/download").content))
    with Image.open(io.BytesIO(z.read("artwork/cover.jpg"))) as im:
        assert im.size == (3000, 3000)


def test_reject_and_restore(client, artist):
    t = _tracks(client, _run_batch(client, artist, 1))[0]
    assert client.post(f"/api/tracks/{t['id']}/reject").json()["status"] == "rejected"
    assert client.post(f"/api/tracks/{t['id']}/restore").json()["status"] == "awaiting_review"


def test_idempotent_no_regeneration(client, artist, monkeypatch):
    b = _run_batch(client, artist, 1)
    t = _tracks(client, b)[0]
    calls = []
    orig = demo.DemoProvider.generate
    monkeypatch.setattr(demo.DemoProvider, "generate", lambda self, *a, **k: calls.append(1) or orig(self, *a, **k))
    with SessionLocal() as s:  # simulate a crash mid-processing
        s.get(Track, t["id"]).status = "processing"
        s.commit()
    assert worker.recover_interrupted() >= 1
    worker.run_pending()
    assert _tracks(client, b)[0]["status"] == "awaiting_review" and calls == []
    assert client.post(f"/api/tracks/{t['id']}/reprocess").status_code == 200
    worker.run_pending()
    assert calls == []  # reprocess reuses the stored original


def test_retry_then_fail_then_manual_retry(client, artist, monkeypatch):
    def boom(self, *a, **k):
        raise ProviderError("provider down")

    monkeypatch.setattr(demo.DemoProvider, "generate", boom)
    b = _run_batch(client, artist, 1)
    t = _tracks(client, b)[0]
    assert t["status"] == "failed" and t["attempts"] == 3 and "provider down" in t["error"]
    monkeypatch.undo()
    assert client.post(f"/api/tracks/{t['id']}/retry").status_code == 200
    worker.run_pending()
    assert _tracks(client, b)[0]["status"] == "awaiting_review"


def test_pause_resume_cancel(client, artist):
    r = client.post(f"/api/artists/{artist['id']}/generate", json={"quantity": 3}).json()
    assert client.post(f"/api/batches/{r['id']}/pause").json()["status"] == "paused"
    assert worker.run_pending() == 0  # paused: nothing runs
    assert client.post(f"/api/batches/{r['id']}/resume").json()["status"] == "running"
    assert client.post(f"/api/batches/{r['id']}/cancel").json()["status"] == "cancelled"
    assert _tracks(client, r["id"]) == []


def test_weekly_cap_and_validation(client):
    a = client.post("/api/artists", json={"name": "Capped", "weekly_cap": 2}).json()
    r = client.post(f"/api/artists/{a['id']}/generate", json={"quantity": 3})
    assert r.status_code == 400 and "settimanale" in r.json()["detail"]
    assert client.post("/api/artists", json={"name": ""}).status_code == 422
    assert client.post("/api/artists", json={"name": "X", "processing_profile": "nope"}).status_code == 422


def test_unavailable_provider_blocks_batch(client, artist):
    preset = artist["presets"][0]
    body = {k: v for k, v in preset.items() if k not in ("id", "artist_id")} | {"provider": "acestep"}
    assert client.put(f"/api/presets/{preset['id']}", json=body).status_code == 200
    r = client.post(f"/api/artists/{artist['id']}/generate", json={})
    assert r.status_code == 400 and "non disponibile" in r.json()["detail"]


def test_home(client, artist):
    h = client.get("/api/home").json()
    assert "stats" in h and "actions" in h and h["stats"]["generation_cost"] == 0.0

"""Integration tests covering validation, web API, playtest, export, replay, and GL."""

from __future__ import annotations

import http.client
import json
import threading
from pathlib import Path

from keystone.app import Engine
from keystone.evidence import (
    Checkpoint,
    camera_path_route,
    capture_route,
    diff_evidence,
    write_evidence,
)
from keystone.export import export_project
from keystone.playtest import RandomPolicy, ScriptedPolicy, make_report, run_bot
from keystone.png import read_png
from keystone.project import load_project, validate_project
from keystone.replay import CommandLog, verify_log
from keystone.web import create_server

from vaultbreak.assets import PROJECT_DIR, build_intro_camera_path
from vaultbreak.game import VaultBreakGame


def test_validate_project_passes() -> None:
    context = load_project(PROJECT_DIR)
    report = validate_project(context, VaultBreakGame())
    assert report["ok"] is True, report["errors"]
    assert report["errors"] == []


def test_export_project_bundle(tmp_path: Path) -> None:
    dest = tmp_path / "bundle"
    summary = export_project(PROJECT_DIR, dest)
    assert summary.get("project") == "vaultbreak" or (dest / "keystone.json").is_file()
    assert (dest / "keystone.json").is_file()
    assert (dest / "vaultbreak" / "game.py").is_file()
    assert (dest / "assets" / "vault_guardian.gltf").is_file()


def test_bot_escape_replay_log_verified() -> None:
    replay_path = PROJECT_DIR / "evidence" / "bot_escape_replay.json"
    assert replay_path.is_file(), "run scripts/capture.py to generate bot_escape_replay.json"
    log = CommandLog.load(replay_path)
    assert log.seed == 42
    assert len(log.frames) > 500

    short_log = CommandLog(seed=log.seed, step=log.step, frames=log.frames[:30])
    det = verify_log(VaultBreakGame, short_log)
    assert det["ok"] is True
    assert det["first"]["distance_moved"] > 0.0


def test_keystone_web_api_endpoints() -> None:
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    server = create_server(
        game,
        host="127.0.0.1",
        port=0,
        prefab_dir=PROJECT_DIR / "prefabs",
        scene_dir=PROJECT_DIR / "scenes",
        animation_dir=PROJECT_DIR / "animations",
        camera_path_dir=PROJECT_DIR / "paths",
        material_dir=PROJECT_DIR / "materials",
        project_dir=PROJECT_DIR,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3.0)
        for endpoint in ("/api/health", "/api/describe", "/api/scene"):
            conn.request("GET", endpoint)
            resp = conn.getresponse()
            body = json.loads(resp.read().decode("utf-8"))
            assert resp.status == 200
            assert isinstance(body, dict)

        payload = json.dumps({"frames": 5, "actions": [{"forward": 1.0}]})
        conn.request(
            "POST",
            "/api/simulate",
            body=payload,
            headers={"Content-Type": "application/json"},
        )
        sim_resp = conn.getresponse()
        sim_body = json.loads(sim_resp.read().decode("utf-8"))
        assert sim_resp.status == 200
        assert sim_body["final"]["distance_moved"] > 0.0
        conn.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def test_keystone_playtest_policies() -> None:
    def factory() -> VaultBreakGame:
        return VaultBreakGame(seed=7, skip_intro=True, persist=False)

    random_transcript = run_bot(factory, RandomPolicy(), frames=30, seed=7)
    random_report = make_report(random_transcript)
    assert random_report["frames"] == 30
    assert len(random_report["hash"]) == 32

    scripted_transcript = run_bot(
        factory,
        ScriptedPolicy([{"forward": 1.0, "held": ["sprint"]}]),
        frames=20,
        seed=7,
    )
    assert scripted_transcript["frames"] == 20


def test_headless_opengl_render_and_report(tmp_path: Path) -> None:
    png_path = tmp_path / "vaultbreak-smoke.png"
    rep_path = tmp_path / "vaultbreak-smoke.json"
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    engine = Engine(game, width=320, height=180, visible=False, ui=True)
    try:
        engine.capture(png_path, rep_path)
    finally:
        engine.close()

    assert png_path.is_file()
    width, height, rgba = read_png(png_path)
    assert (width, height) == (320, 180)
    assert len(rgba) == 320 * 180 * 4

    report = json.loads(rep_path.read_text(encoding="utf-8"))
    assert report["ui"]["visible"] is True
    assert report["stats"]["mean_luma"] > 5.0
    assert report["stats"]["content_ratio"] > 0.1


def test_evidence_route_capture_and_diff(tmp_path: Path) -> None:
    game = VaultBreakGame(seed=42, skip_intro=False, persist=False)
    route = camera_path_route(
        build_intro_camera_path(game.sim.level),
        frames=4,
        name="vaultbreak-smoke-route",
        checkpoints=(Checkpoint(1, "start"), Checkpoint(4, "end")),
    )
    route_dir = tmp_path / "route"
    engine = Engine(game, width=160, height=90, visible=False, ui=False)
    try:
        summary = capture_route(engine, route, route_dir)
    finally:
        engine.close()

    write_evidence(route_dir / "summary.json", summary)
    diff = diff_evidence(summary, summary)
    assert diff["changed"] is False
    assert (route_dir / "0001-start.png").is_file()
    assert (route_dir / "0004-end.png").is_file()

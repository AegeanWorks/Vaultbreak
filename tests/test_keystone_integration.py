"""Integration tests covering validation, web API, playtest, export, replay, and GL."""

from __future__ import annotations

import http.client
import json
import threading
from pathlib import Path

import pytest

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
from keystone.testing import verify_determinism_across_processes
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


def test_tactical_frames_override_completes_camera_blend(tmp_path, monkeypatch) -> None:
    """A short tactical capture must still reach the overhead camera."""
    import scripts.capture as capture

    factors: list[float] = []
    original = capture.VaultBreakGame.update

    def spy(self, dt, actions):
        result = original(self, dt, actions)
        factors.append(self.camera_blend_state()["factor"])
        return result

    monkeypatch.setattr(capture.VaultBreakGame, "update", spy)
    capture.capture_shot(
        "tactical", tmp_path / "t.png", frames=3, width=64, height=64
    )
    assert factors[-1] >= 1.0


@pytest.mark.parametrize("mode", ["floor4", "floor5", "tactical"])
def test_capture_modes_honour_frames_override(mode, tmp_path) -> None:
    """--frames must control the floor4/floor5/tactical step counts."""
    import scripts.capture as capture

    calls: list = []
    original = capture.VaultBreakGame.update

    def counting_update(self, dt, actions):
        calls.append(dt)
        return original(self, dt, actions)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(capture.VaultBreakGame, "update", counting_update)
    try:
        out = tmp_path / f"{mode}.png"
        capture.capture_shot(mode, out, frames=3, width=64, height=64)
    finally:
        monkeypatch.undo()
    # Tactical keeps a fixed ~28-frame camera-blend settle after the toggle;
    # the bot-driving loop still honours frames (3 vs the default 90/28).
    limit = 40 if mode == "tactical" else 10
    assert len(calls) <= limit


def test_capture_all_does_not_ignore_report() -> None:
    """--mode all must not silently ignore --report."""
    import scripts.capture as capture

    with pytest.raises(SystemExit) as exc:
        capture.main(["--mode", "all", "--report", "out.json"])
    assert exc.value.code == 2


def test_demo_accepts_equals_seed_form() -> None:
    """The conventional --seed=N form must be honoured by demo.py."""
    import subprocess
    import sys

    out = subprocess.check_output(
        [sys.executable, str(PROJECT_DIR / "demo.py"), "--scripted", "--seed=42"],
        text=True,
        timeout=60.0,
    )
    assert "SEED: 42" in out


def test_inventory_lists_all_documented_controls() -> None:
    """The AI-compat control inventory must cover the README's controls."""
    import subprocess
    import sys

    out = subprocess.check_output(
        [sys.executable, str(PROJECT_DIR / "inventory.py")],
        text=True,
        timeout=30.0,
    )
    names = {
        line.split("|")[1]
        for line in out.splitlines()
        if line.startswith("control|")
    }
    assert {"look", "hide-hud", "release-cursor", "quit"} <= names


def test_demo_rank_delta_uses_real_initial_rank() -> None:
    """The scripted demo's rank delta must start from the sim's real rank."""
    import subprocess
    import sys

    from vaultbreak.sim import VaultSim

    out = subprocess.check_output(
        [sys.executable, str(PROJECT_DIR / "demo.py"), "--scripted"],
        text=True,
        timeout=60.0,
    )
    assert f"rank={VaultSim().rank}->" in out
    assert "rank=NONE->" not in out


def test_route_evidence_rejects_invalid_floor(capsys) -> None:
    """An out-of-range --floor must be an argparse usage error, not a crash."""
    import scripts.route_evidence as route_evidence

    with pytest.raises(SystemExit) as exc:
        route_evidence.main(["--floor", "9", "--out", "unused"])
    assert exc.value.code == 2
    assert "1..5" in capsys.readouterr().err


def test_capture_all_honours_out_dir(monkeypatch, tmp_path) -> None:
    """--mode all must write to --out, not overwrite canonical evidence."""
    import scripts.capture as capture

    seen: dict = {}
    monkeypatch.setattr(
        capture,
        "capture_all_evidence",
        lambda evidence_dir=None, **kw: seen.update(dir=evidence_dir, kw=kw),
    )
    target = tmp_path / "out"
    capture.main(["--mode", "all", "--out", str(target)])
    assert seen["dir"] == target


def test_inventory_music_handler_is_runtime_toggle() -> None:
    """The music handler must point at the runtime toggle, not a WAV writer."""
    import subprocess
    import sys

    out = subprocess.check_output(
        [sys.executable, str(PROJECT_DIR / "inventory.py")],
        text=True,
        timeout=30.0,
    )
    assert "handler|music|vaultbreak.game:VaultBreakGame._toggle_music" in out


def test_committed_replay_matches_pinned_hash() -> None:
    """The replay gate's pinned hash must match the committed evidence."""
    import json
    import re

    project = json.loads(
        (PROJECT_DIR / ".aikit" / "project.json").read_text(encoding="utf-8")
    )
    expected = re.search(
        r"--expect-hash\s+([0-9a-f]+)", project["gates"]["replay"]
    ).group(1)
    log = CommandLog.load(PROJECT_DIR / "evidence" / "bot_escape_replay.json")
    result = verify_log(VaultBreakGame, log)
    assert result["ok"] is True
    assert result["hash"] == expected


def test_capture_all_honours_cli_overrides(monkeypatch) -> None:
    """--mode all must pass seed/size/frames through like single modes do."""
    import scripts.capture as capture

    seen: list[dict] = []

    def record(_mode, _out, _rep=None, **kwargs):
        seen.append(kwargs)

    def record_path(path, **kwargs):
        seen.append(kwargs)
        return path

    monkeypatch.setattr(capture, "capture_shot", record)
    monkeypatch.setattr(capture, "export_bot_replay", record_path)
    monkeypatch.setattr(capture, "render_soundtrack", record_path)
    monkeypatch.setattr(capture, "render_alert_soundtrack", record_path)
    capture.main(
        [
            "--mode", "all",
            "--seed", "7",
            "--width", "320",
            "--height", "180",
            "--frames", "5",
        ]
    )
    assert seen
    assert any(kwargs.get("seed") == 7 for kwargs in seen)
    assert any(kwargs.get("width") == 320 for kwargs in seen)
    assert any(kwargs.get("frames") == 5 for kwargs in seen)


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
        # A loaded CI host can stall a local request past 3 s; keep the socket
        # generous so this shield fails on behaviour, not machine contention.
        conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10.0)
        for endpoint in ("/api/health", "/api/describe", "/api/scene", "/api/editor", "/api/inspector"):
            conn.request("GET", endpoint)
            resp = conn.getresponse()
            body = json.loads(resp.read().decode("utf-8"))
            assert resp.status == 200
            assert isinstance(body, dict)

        def post_json(route: str, data: dict) -> dict:
            conn.request(
                "POST",
                route,
                body=json.dumps(data),
                headers={"Content-Type": "application/json"},
            )
            post_resp = conn.getresponse()
            parsed = json.loads(post_resp.read().decode("utf-8"))
            assert post_resp.status == 200, parsed
            return parsed

        val_doc = post_json("/api/editor", {"action": "validate_scene"})
        assert isinstance(val_doc, dict)
        sel_doc = post_json("/api/editor", {"action": "select", "id": "security_switch"})
        # Keystone exposes the ordered selection set as the canonical contract (ADR-1025);
        # selected_id is the backward-compatible primary node when present.
        assert sel_doc["selected_ids"][0] == "security_switch"
        if "selected_id" in sel_doc:
            assert sel_doc["selected_id"] == "security_switch"
        sw_node = next(n for n in sel_doc["nodes"] if n["id"] == "security_switch")
        orig_pos = list(sw_node["transform"]["position"])
        moved_doc = post_json(
            "/api/editor",
            {"action": "transform", "id": "security_switch", "position": [4.0, 2.0, 5.0]},
        )
        moved_node = next(n for n in moved_doc["nodes"] if n["id"] == "security_switch")
        assert moved_node["transform"]["position"] == [4.0, 2.0, 5.0]
        undone_doc = post_json("/api/editor", {"action": "undo"})
        undone_node = next(n for n in undone_doc["nodes"] if n["id"] == "security_switch")
        assert undone_node["transform"]["position"] == orig_pos
        redone_doc = post_json("/api/editor", {"action": "redo"})
        redone_node = next(n for n in redone_doc["nodes"] if n["id"] == "security_switch")
        assert redone_node["transform"]["position"] == [4.0, 2.0, 5.0]

        sim_body = post_json(
            "/api/simulate",
            {"frames": 5, "actions": [{"forward": 1.0}]},
        )
        assert sim_body["final"]["distance_moved"] > 0.0
        conn.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def test_cross_process_determinism_hash_seeds() -> None:
    result = verify_determinism_across_processes(
        PROJECT_DIR / "play.py",
        ("--simulate", "--frames", "60"),
        seeds=("0", "42"),
        cwd=PROJECT_DIR,
    )
    assert result["ok"] is True
    assert len(result["hashes"]) == 2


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

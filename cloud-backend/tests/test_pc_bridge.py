"""Isolated tests for reverse Windows PC local file bridge (Desktop & Documents)."""
from __future__ import annotations

import asyncio
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.pc_bridge import sanitize_rel_path
from app.zivora_compat import BASE
from test_cloud_e2e import PlannerDecision, ScriptedPlanner, _await_run, _call, _make_test_app

ORIGIN = "https://testserver"


def test_pc_bridge_path_validation():
    assert sanitize_rel_path("report.pdf") == "report.pdf"
    assert sanitize_rel_path(r"sub\demo\slides.pptx") == "sub/demo/slides.pptx"
    for bad in ("", "../secret.txt", "a/../../b", "/etc/passwd", r"C:\Windows\win.ini", "bad\x00name"):
        with pytest.raises(ValueError):
            sanitize_rel_path(bad)


def test_pc_bridge_token_and_end_to_end_fetch(monkeypatch, tmp_path):
    monkeypatch.setenv("GROKBOT_ORIGIN", ORIGIN)
    monkeypatch.setenv("GROKBOT_DESKTOP", "1")
    app = _make_test_app(tmp_path)
    c = app.state.container
    c.db.register_device("paired-phone", "phone")
    bearer = {"Authorization": "Bearer paired-phone"}

    c.runner.planner = ScriptedPlanner([
        _call("pc_search_files", query="软创赛", folder="desktop"),
        _call("pc_fetch_file", root="desktop", rel_path="软创赛答辩.txt", reason="把电脑桌面文件发到手机"),
        PlannerDecision(kind="done", content="已将你电脑桌面上的「软创赛答辩.txt」发送到当前对话。"),
    ])

    with TestClient(app, base_url=ORIGIN) as api:
        # 1) Unauthenticated pc-bridge token request must fail with 401
        assert api.post(BASE + "/pc-bridge/token").status_code == 401

        # Pair desktop session and mint a dedicated revocable windows-pc-bridge token
        code = api.post("/api/devices/desktop-code", headers=bearer).json()
        api.headers.update({"Origin": ORIGIN})
        assert api.post(BASE + "/auth/pair", json=code).is_success
        me = api.get(BASE + "/me").json()
        assert api.post(BASE + "/pc-bridge/token").status_code == 403  # Missing CSRF
        api.headers.update({"X-CSRF-Token": me["csrf"]})
        issued = api.post(BASE + "/pc-bridge/token", json={"device_id": "win-test-pc"}).json()
        assert issued["ok"] and issued["token"]
        pc_token = issued["token"]
        pc_auth = {"Authorization": f"Bearer {pc_token}"}

        # 2) Unauthorized WebSocket must close with 4401
        with pytest.raises(Exception):
            with api.websocket_connect("wss://testserver/api/pc-bridge", headers={"Authorization": "Bearer wrong"}):
                pass

        # 3) Connect mock Windows PC bridge in background thread and run full LLM tool pipeline
        file_bytes = "软创赛演示文档内容-Desktop-Verified".encode("utf-8")
        bridge_ready = threading.Event()
        stop_flag = threading.Event()
        errors: list[Exception] = []

        def run_pc_mock():
            try:
                with api.websocket_connect("wss://testserver/api/pc-bridge", headers=pc_auth) as ws:
                    ws.send_json({
                        "type": "hello",
                        "platform": "windows",
                        "pc_id": "win-test-pc",
                        "pc_name": "TEST-LAPTOP",
                        "roots": ["desktop", "documents"],
                    })
                    ack = ws.receive_json()
                    assert ack["ok"] is True
                    bridge_ready.set()
                    while not stop_flag.is_set():
                        msg = ws.receive_json()
                        mtype = msg.get("type")
                        cmd_id = msg.get("command_id", "")
                        if mtype == "pc_search_files":
                            ws.send_json({
                                "type": "pc_search_result",
                                "command_id": cmd_id,
                                "result": {
                                    "ok": True,
                                    "count": 1,
                                    "files": [{
                                        "root": "desktop",
                                        "folder_label": "桌面",
                                        "rel_path": "软创赛答辩.txt",
                                        "name": "软创赛答辩.txt",
                                        "size_bytes": len(file_bytes),
                                        "modified_at": "2026-12-19 19:00",
                                    }],
                                },
                            })
                        elif mtype == "pc_fetch_file":
                            tid = msg["transfer_id"]
                            up = api.post(
                                f"/api/pc-bridge/push/{tid}",
                                headers=pc_auth,
                                files={"file": ("软创赛答辩.txt", file_bytes, "text/plain")},
                            )
                            assert up.status_code == 200
                            ws.send_json({
                                "type": "pc_fetch_result",
                                "command_id": cmd_id,
                                "result": {"ok": True, "name": "软创赛答辩.txt", "size_bytes": len(file_bytes)},
                            })
                            break
            except Exception as exc:
                errors.append(exc)
                bridge_ready.set()

        t = threading.Thread(target=run_pc_mock, daemon=True)
        t.start()
        assert bridge_ready.wait(timeout=5)
        assert not errors

        # Check status endpoint sees connected PC
        st = api.get("/api/pc-bridge/status", headers=bearer).json()
        assert st["connected"] is True and st["pcs"][0]["pc_name"] == "TEST-LAPTOP"

        # Phone submits request -> LLM calls pc_search_files -> pc_fetch_file -> attachment delivered!
        submit_res = api.post(
            "/api/threads/thread-bot-guide/messages",
            headers=bearer,
            json={"text": "把我电脑桌面上的软创赛答辩文件发我", "client_message_id": "pc-fetch-1"},
        ).json()
        run = _await_run(c, submit_res["run_id"], "completed")
        assert run["outcome"] == "succeeded"
        stop_flag.set()
        t.join(timeout=5)
        assert not errors

        msgs = c.db.list_messages("thread-bot-guide")
        bot_msg = [m for m in msgs if m["role"] == "bot"][-1]
        atts = bot_msg["meta"].get("attachments", [])
        assert len(atts) == 1
        assert atts[0]["name"] == "软创赛答辩.txt"
        dl = api.get(f"/api/uploads/{atts[0]['id']}", headers=bearer)
        assert dl.status_code == 200
        assert dl.content == file_bytes

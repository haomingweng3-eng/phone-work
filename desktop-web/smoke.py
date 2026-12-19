"""Serve only synthetic station data. Run with a freshly built private directory."""
import os
import sys
import tempfile
import threading
import subprocess
import time
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root / "cloud-backend/tests"))
import uvicorn
import httpx
from fastapi.staticfiles import StaticFiles

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
    base = Path(folder)
    origin = "http://127.0.0.1:18953"
    os.environ.update(GROKBOT_DESKTOP="1",GROKBOT_ORIGIN=origin,GROKBOT_DATA_DIR=str(base/"global"),
                      GROKBOT_WORKSPACE_DIR=str(base/"global/workspace"),PYTEST_CURRENT_TEST="desktop")
    from test_cloud_e2e import _make_test_app, ScriptedPlanner, _call
    app = _make_test_app(base)
    c = app.state.container
    app.mount("/grok",StaticFiles(directory=sys.argv[1],html=True))
    c.db.register_device("synthetic","test")
    c.db.add_message("thread-bot-guide","bot-guide","user","报名统计历史")
    c.runner.planner = ScriptedPlanner([_call("email_send")])
    if os.environ.get("PW_ROSTER"):
        for _ in range(2):
            bot = c.db.create_bot("Twin")
            c.db.create_quick_thread("Twin",bot["id"])
        saved = c.db.create_quick_thread("Twin",bot["id"])
        c.db.add_message(saved["id"],bot["id"],"user","",meta={"attachments":[{"id":"fixture"}]})
        pinned = c.db.create_quick_thread("Twin",bot["id"])
        c.db.update_thread(pinned["id"],pinned=True)
    s4 = os.environ.get("PW_S4")
    if s4:
        from test_s4 import configure_handoff
        started, release = threading.Event(), threading.Event()
        configure_handoff(c, started, release)

        @app.get("/test/ready")
        def ready():
            return started.wait(8)

        @app.post("/test/release")
        def resume():
            release.set()
            return True

        app.mount("/",StaticFiles(directory=root/"dist",html=True))
    elif os.environ.get("PW_HANDOFF"):
        from fastapi.responses import HTMLResponse
        from test_cloud_e2e import PlannerDecision

        @app.get("/practice", response_class=HTMLResponse)
        async def practice():
            return """<title>练习页</title><button style="width:300px;height:120px"
              onclick="this.textContent='退出登录';document.title='个人中心'">确认身份</button>"""
        c.runner.planner = ScriptedPlanner([_call("browser_navigate",url=origin+"/practice"),
            _call("browser_request_takeover",reason="login"), PlannerDecision(kind="done",content="已核实登录")])
    server = uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=18953,log_level="error",access_log=False,timeout_graceful_shutdown=1))
    worker = threading.Thread(target=server.run,daemon=True)
    worker.start()
    try:
        for _ in range(200):
            if server.started: break
            time.sleep(.05)
        assert server.started
        response = httpx.post(origin+"/api/devices/desktop-code",headers={"Authorization":"Bearer synthetic"},trust_env=False)
        subprocess.run(["node",str(Path(__file__).with_suffix(".cjs"))],input=response.json()["code"],
                       text=True,check=True,timeout=65)
        if os.environ.get("PW_DOCK"):
            sys.exit(0)
        if os.environ.get("PW_ROSTER"):
            new = [b for b in c.db.list_bots() if b["name"]=="Single"]
            assert len(new)==1
            assert len([t for t in c.db.list_threads() if t["bot_id"]==new[0]["id"]])==1
            assert len([t for t in c.db.list_threads() if t["title"]=="Twin"])==6
            sys.exit(0)
        assert len(c.db.list_artifacts()) == 1
        if s4:
            assert c.db.list_artifacts()[0]["name"] == "net.xlsx"
            assert len([m for m in c.db.list_messages("thread-bot-guide") if m["role"]=="user"]) == 3
        else:
            assert len([m for m in c.db.list_messages("thread-bot-guide") if m["content"]=="核对报名"]) == 1
        assert sum(e["type"]=="run.started" for e in c.db.list_events_after(0)) == 1
    finally:
        server.should_exit=True
        worker.join(10)
        from app.main import app as default
        default.state.container.db._conn.close()
        c.db._conn.close()

import time
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from test_cloud_e2e import _make_test_app, _await_run, ScriptedPlanner, _call
from app.zivora_compat import desktop_input, BASE

ORIGIN = "https://testserver"
CHAT = BASE + "/chats/thread-bot-guide"


def test_desktop(monkeypatch,tmp_path):
    monkeypatch.setenv("GROKBOT_ORIGIN",ORIGIN)
    monkeypatch.setenv("GROKBOT_DESKTOP","1")
    app = _make_test_app(tmp_path)
    c = app.state.container
    c.db.register_device("paired","phone")
    c.runner.planner = ScriptedPlanner([_call("email_send")])
    bearer = {"Authorization":"Bearer paired"}
    with TestClient(app,base_url=ORIGIN) as api:
        assert api.get(BASE+"/me",headers=bearer).status_code == 401
        code = api.post("/api/devices/desktop-code",headers=bearer).json()
        assert api.post(BASE+"/auth/pair",json=code).status_code == 403
        api.headers.update({"Origin":ORIGIN})
        assert api.post(BASE+"/auth/pair",json=code).is_success
        assert api.post(BASE+"/auth/pair",json=code).status_code == 401
        me = api.get(BASE+"/me").json()
        assert api.post(CHAT+"/messages",json={}).status_code == 403
        assert api.get("/api/health").status_code == 401
        api.headers.update({"X-CSRF-Token":me["csrf"]})
        assert api.get(BASE+"/bots").json()["bots"]
        created = api.post(BASE+"/bots", json={"name":"test","instructions":"test role"}).json()
        assert created["instructions"] == "test role"
        assert api.post(BASE+"/bots", json={"name":"test","instructions":"test role"}).status_code == 409
        other = c.db.create_bot(name="test", system_prompt="test role")
        c.db.duplicate_bots = {other["id"]:created["id"]}
        redundant = c.db.create_quick_thread("test", created["id"])
        assert redundant["id"] not in {t["id"] for t in c.db.summary()["threads"]}
        assert c.db.get_bot(other["id"])
        assert other["id"] not in {b["id"] for b in c.db.list_bots()}
        assert other["id"] not in {t["bot_id"] for t in c.db.summary()["threads"]}
        assert other["id"] not in {t["bot_id"] for t in c.db.list_threads()}
        c.db.create_quick_thread("important",other["id"])
        assert other["id"] in {b["id"] for b in c.db.list_bots()}
        assert api.patch(BASE+"/bots/"+created["id"],json={"instructions":"updated"}).json()["instructions"] == "updated"
        assert c.db.get_bot(created["id"])["system_prompt"] == "updated"
        assert api.get(BASE+"/chats").json()["chats"]
        with pytest.raises(WebSocketDisconnect):
            with api.websocket_connect("wss://testserver/zivora-api/control?mode=watch&chat_id=thread-bot-guide",
                                       headers={"origin":"https://wrong.invalid"}):
                pass
        url = "/api/threads/thread-bot-guide/messages"
        rid = api.post(url,headers=bearer,json={"text":"审批邮件","client_message_id":"start"}).json()["run_id"]
        _await_run(c,rid,"waiting_approval")
        state = api.get(CHAT+"/status").json()
        mail = state["requests"][0]
        assert state["activity"] == "waiting" and "mail" in mail["data"]
        assert api.post(CHAT+"/requests/"+mail["id"],json={"value":{"approved":True}}).status_code == 409
        upload = BASE+"/uploads?chat_id=thread-bot-guide&upload_id=img"
        def add():
            return api.post(upload,files={"file":("crop.txt",b"sample")}).json()["id"]
        aid = add()
        assert add() == aid
        assert api.get(BASE+"/uploads/"+aid).content == b"sample"
        body = dict(text="补充",intent="steer",expected_run_id=rid,attachments=[aid],client_message_id="m")
        for _ in range(30):
            result = api.post(CHAT+"/messages",json=body).json()
            assert result["run_id"] == rid
            assert api.get(CHAT+"/receipts/m").json()["message_id"] == result["message_id"]
        assert len(c.runner.active_run_for_thread("thread-bot-guide").steers) == 1
        assert api.post(CHAT+"/stop",json={"run_id":"stale"}).status_code == 409
        assert api.post(CHAT+"/stop",json={"run_id":rid}).is_success
        assert api.post(CHAT+"/stop",json={"run_id":rid}).status_code == 409
        assert api.delete("/api/devices/desktops/"+me["session_id"],headers=bearer).is_success
        assert api.get(BASE+"/library").status_code == 401


def test_control():
    with pytest.raises(ValueError):
        desktop_input(dict(action="key", text="oops"),100,100)
    assert desktop_input(dict(action="key",text="backspace"),100,100)["key"] == "Backspace"
    assert desktop_input(dict(action="scroll",direction="up"),100,100)["dy"] < 0
    assert desktop_input(dict(action="right_click",x=99,y=0),100,100)["nx"] == .99
    assert desktop_input(dict(action="type",text="你好"),100,100)["text"] == "你好"
    drag = desktop_input(dict(action="left_click_drag",startX=10,startY=20,x=90,y=25,points=[[30,21,20],[60,23,25]]),100,100)
    assert drag["action"] == "drag" and drag["nx1"] == .1 and drag["nx2"] == .9 and len(drag["points"]) == 2
    with pytest.raises(ValueError):
        desktop_input(dict(action="left_click_drag",startX=-1,startY=0,x=50,y=50),100,100)

def test_shared_browser_and_revocation(monkeypatch,tmp_path):
    from unittest.mock import AsyncMock
    from test_cloud_e2e import PlannerDecision
    monkeypatch.setenv("GROKBOT_ORIGIN", ORIGIN)
    monkeypatch.setenv("GROKBOT_DESKTOP", "1")
    app = _make_test_app(tmp_path)
    c = app.state.container
    c.db.register_device("paired", "phone")
    c.runner.planner = ScriptedPlanner([_call("browser_request_takeover", reason="login"),
                                        PlannerDecision(kind="done",content="已核实")])
    monkeypatch.setattr(c.browser,"capture_frame",AsyncMock(return_value=b"jpeg"))
    monkeypatch.setattr(c.browser,"human_input",AsyncMock(return_value={"ok":True}))
    monkeypatch.setattr(c.browser,"agent_read_page",AsyncMock(return_value={
        "ok":True,"title":"个人中心","text":"退出登录","elements":[]}))
    bearer = {"Authorization":"Bearer paired"}
    path = "wss://testserver/zivora-api/control?chat_id=thread-bot-guide&mode="
    with TestClient(app,base_url=ORIGIN) as api:
        code = api.post("/api/devices/desktop-code",headers=bearer).json()
        api.headers.update({"Origin":ORIGIN})
        assert api.post(BASE+"/auth/pair",json=code).is_success
        sid = api.get(BASE+"/me").json()["session_id"]
        with api.websocket_connect(path+"watch") as watch:
            assert watch.receive_json()["type"] == "frame"
            assert watch.receive_bytes() == b"jpeg"
            with api.websocket_connect("wss://testserver/api/control?thread_id=thread-bot-guide&takeover=true",
                                       headers=bearer) as phone:
                assert phone.receive_json()["claimed"]
                assert phone.receive_bytes() == b"jpeg"
                with api.websocket_connect(path+"control") as denied:
                    assert denied.receive_json()["type"] == "closed"
                watch.send_json({"type":"input","action":"key","text":"enter"})
                assert watch.receive_json()["type"]=="error"
                c.browser.human_input.assert_not_called()
        rid = api.post("/api/threads/thread-bot-guide/messages",headers=bearer,json={"text":"登录"}).json()["run_id"]
        _await_run(c,rid,"waiting_takeover")
        request_id = api.get(CHAT+"/status").json()["requests"][0]["id"]
        control = path+"control&request_id="+request_id
        with api.websocket_connect(control) as pc:
            frame = pc.receive_json()
            pc.receive_bytes()
            pc.send_json(dict(type="input",action="left_click",x=1,y=1,frame_id="old"))
            assert pc.receive_json()["type"]=="error"
            pc.send_json(dict(type="input",action="left_click",x=1,y=1,frame_id=frame["frame_id"]))
            assert pc.receive_json()["type"]=="input_ack"
        assert c.db.get_run(rid)["status"]=="waiting_takeover"
        with api.websocket_connect(control) as pc:
            pc.receive_json()
            pc.receive_bytes()
            pc.send_json({"type":"done"})
            assert pc.receive_json()["type"]=="handed_back"
        _await_run(c,rid)
        assert c.browser.agent_read_page.await_count == 1
        with pytest.raises(WebSocketDisconnect):
            with api.websocket_connect(control):
                pass
        with api.websocket_connect(path+"control") as pc:
            frame = pc.receive_json()
            pc.receive_bytes()
            assert api.delete("/api/devices/desktops/"+sid,headers=bearer).is_success
            pc.send_json(dict(type="input",action="key",text="enter",frame_id=frame["frame_id"]))
            assert pc.receive()["code"]==4401
        assert c.browser.human_input.await_count == 1
        assert not c.browser.handoff.human_active

def test_desktop_session_restart(monkeypatch,tmp_path):
    monkeypatch.setenv("GROKBOT_ORIGIN",ORIGIN)
    monkeypatch.setenv("GROKBOT_DESKTOP","1")
    bearer = {"Authorization":"Bearer paired"}
    app = _make_test_app(tmp_path)
    app.state.container.db.register_device("paired","phone")
    with TestClient(app,base_url=ORIGIN) as api:
        code = api.post("/api/devices/desktop-code",headers=bearer).json()
        assert api.post(BASE+"/auth/pair",json=code,headers={"Origin":ORIGIN}).is_success
        cookie = api.cookies
        me = api.get(BASE+"/me").json()
    with TestClient(_make_test_app(tmp_path),base_url=ORIGIN,cookies=cookie) as api:
        assert api.get(BASE+"/me").json()["csrf"] == me["csrf"]
        assert api.delete("/api/devices/desktops/"+me["session_id"],headers=bearer).is_success
    with TestClient(_make_test_app(tmp_path),base_url=ORIGIN,cookies=cookie) as api:
        assert api.get(BASE+"/me").status_code == 401

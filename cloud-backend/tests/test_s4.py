"""Offline S4 acceptance. Only synthetic data, temporary stores and scripted planners."""
import asyncio
import io
import threading
import time
from openpyxl import load_workbook
from fastapi.testclient import TestClient
from test_cloud_e2e import _make_test_app, _call, ScriptedPlanner, PlannerDecision
from app.zivora_compat import BASE

ORIGIN = "https://testserver"
T = "thread-bot-guide"
CHAT = BASE + "/chats/" + T
PHONE = "/api/threads/" + T


def paired(tmp_path, monkeypatch):
    monkeypatch.setenv("GROKBOT_ORIGIN", ORIGIN)
    monkeypatch.setenv("GROKBOT_DESKTOP", "1")
    app = _make_test_app(tmp_path)
    app.state.container.db.register_device("phone-a", "phone")
    return app


def desktop(pc, phone):
    code = phone.post("/api/devices/desktop-code").json()
    pc.headers.update({"Origin": ORIGIN})
    assert pc.post(BASE+"/auth/pair", json=code).is_success
    pc.headers.update({"X-CSRF-Token":pc.get(BASE+"/me").json()["csrf"]})


def mobile(app):
    return TestClient(app, base_url=ORIGIN, headers={"Authorization": "Bearer phone-a"})


def configure_handoff(c, started, release):
    code = """from openpyxl import Workbook
wb = Workbook()
ws = wb.active
ws.append(['城市','净额(元)'])
for city,gross,refund in [('杭州',120,20),('上海',90,10)]:
    ws.append([city,gross-refund])
wb.save('artifacts/net.xlsx')
print('saved net.xlsx')
"""

    class Plan(ScriptedPlanner):
        async def next_step(self, messages, **options):
            if not started.is_set():
                started.set()
                assert await asyncio.to_thread(release.wait, 25)
                return _call("save_document", filename="stale.txt", content="old")
            assert "扣除退款" in str(messages)
            return await super().next_step(messages, **options)

    c.runner.planner = Plan([_call("run_python", code=code, purpose="计算净额"),
                             _call("share_file", path="artifacts/net.xlsx"),
                             PlannerDecision(kind="done", content="净额表 net.xlsx 已生成，杭州100元，上海80元。")])


def test_handoff(tmp_path, monkeypatch):
    app = paired(tmp_path, monkeypatch)
    c = app.state.container
    started, release = threading.Event(), threading.Event()
    configure_handoff(c, started, release)
    with TestClient(app, base_url=ORIGIN) as pc:
        phone = mobile(app)
        phone.portal = pc.portal  # same ASGI loop, independent cookies and connection lifetime
        desktop(pc, phone)
        msg = dict(text="制作 Excel，杭州收入120退款20，上海收入90退款10，先按收入汇总", client_message_id="p")
        rid = phone.post(PHONE+"/messages", json=msg).json()["run_id"]
        assert started.wait(6)
        phone.close()
        change = dict(text="改为扣除退款后按城市统计净额", intent="steer",
                      expected_run_id=rid, client_message_id="pc")
        assert pc.post(CHAT+"/messages", json=change).json()["mode"] == "steered"
        release.set()
        for _ in range(300):
            run = c.db.get_run(rid)
            if run["finished_at"]:
                break
            time.sleep(.05)
        assert run["status"] == "completed", run
        phone = mobile(app)
        phone.portal = pc.portal  # same ASGI loop, independent cookies and connection lifetime
        assert phone.get(PHONE+"/receipts/p").json()["run_id"] == rid
        history = phone.get(PHONE+"/messages").json()["messages"]
        assert [m["content"] for m in history if m["role"]=="user"] == [msg["text"],change["text"]]
        files = c.db.list_artifacts()
        assert [a["name"] for a in files] == ["net.xlsx"]
        url = "/uploads/"+files[0]["id"]
        raw = phone.get("/api"+url).content
        assert raw == pc.get(BASE+url).content
        guest = TestClient(app, base_url=ORIGIN)
        guest.portal = pc.portal
        try:
            assert guest.get(BASE+url).status_code == 401
            assert guest.get("/api"+url).status_code == 401
        finally:
            guest.close()
        assert list(load_workbook(io.BytesIO(raw)).active.values) == [
            ("城市","净额(元)"), ("杭州",100), ("上海",80)]
        phone.close()


def test_disconnect_replay_and_revoke(tmp_path, monkeypatch):
    import socket
    import json
    import httpx
    import uvicorn
    from app.zivora_compat import COOKIE
    from test_cloud_e2e import _await_run

    app = paired(tmp_path, monkeypatch)
    c = app.state.container
    c.runner.planner = ScriptedPlanner([PlannerDecision(kind="done", content="收到样本") for _ in range(31)])
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    base = "http://127.0.0.1:%s" % sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="error", timeout_graceful_shutdown=3))
    worker = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
    worker.start()
    try:
        for _ in range(200):
            if server.started:
                break
            time.sleep(.02)
        assert server.started
        with httpx.Client(base_url=base, trust_env=False, headers={"Authorization":"Bearer phone-a"}) as phone, \
                httpx.Client(base_url=base, trust_env=False, headers={"Origin":ORIGIN}, timeout=22) as pc:
            code = phone.post("/api/devices/desktop-code").json()
            assert pc.post(BASE+"/auth/pair", json=code).is_success
            # Test loopback only. Production cookie stays Secure.
            pc.headers["Cookie"] = COOKIE+"="+pc.cookies[COOKIE]
            me = pc.get(BASE+"/me").json()
            pc.headers["X-CSRF-Token"] = me["csrf"]
            seen, times, restore = set(), [], []
            for i in range(30):
                key = "lost-"+str(i)
                start = time.perf_counter()
                with pc.stream("GET",CHAT+"/stream") as stream:
                    assert stream.status_code == 200
                    def packets():
                        seq = None
                        for line in stream.iter_lines():
                            if line.startswith("id: "):
                                seq = int(line[4:])
                            elif line.startswith("data: "):
                                assert seq is not None
                                yield {**json.loads(line[6:]), "event_id": seq}
                                seq = None
                    events = packets()
                    initial = next(events)
                    assert len([m for m in initial["messages"] if m["role"]=="user"]) == i
                    restore.append(time.perf_counter()-start)
                    body = dict(text="测试样本 "+str(i),client_message_id=key)
                    start = time.perf_counter()
                    with phone.stream("POST", PHONE+"/messages", json=body) as dropped:
                        assert dropped.is_success  # close without reading the response body
                    for event in events:
                        messages = event.get("messages") or [event.get("message",{})]
                        if any(m.get("text")==body["text"] for m in messages):
                            break
                    else:
                        raise AssertionError("event missing")
                    times.append(time.perf_counter()-start)
                    result = phone.post(PHONE+"/messages",json=body).json()
                    assert result["replayed"]
                    rid = result["run_id"]
                    assert rid not in seen
                    seen.add(rid)
                    assert pc.get(CHAT+"/receipts/"+key).json()["run_id"] == rid
                    _await_run(c,rid)
                    if i==29:
                        assert len(c.runner.planner.received_messages)==30
                        assert sum(m["role"]=="user" for m in c.db.list_messages(T))==30
                        assert phone.delete("/api/devices/desktops/"+me["session_id"]).is_success
                        assert pc.get(BASE+"/me").status_code == 401
                        # Earlier packets may already be buffered in the TCP connection.
                        boundary = c.db.last_event_seq()
                        assert phone.post(PHONE+"/messages", json=dict(text="revoked",client_message_id="later")).is_success
                        assert all(e["event_id"] <= boundary for e in events)
                        assert pc.get(CHAT+"/stream").status_code == 401
            print("loopback n=30 post-to-SSE p95=%.3fs reconnect-max=%.3fs" % (sorted(times)[28],max(restore)))
    finally:
        server.should_exit=True
        worker.join(8)
        sock.close()
        assert not worker.is_alive()


def test_soft_error_cart():
    import pytest
    from app.verifier import DeliveryVerifier
    from app.planner import PlannerError
    from unittest.mock import Mock
    from types import SimpleNamespace

    v = DeliveryVerifier(Mock())
    request = "把商品加入购物车，不要付款"
    click = {"selector":"加入购物车"}
    v.record("browser_click", click, {"ok":True}, [])
    assert v.submission["kind"] == "cart"
    page = {"ok":True,"status":200,"text":"登录成功\n页面开小差了，请重试"}
    v.record("browser_read_page", {}, page, [])
    assert page["receipt_status"] == "unknown"
    for label in ("加入购物车", "确认支付", "立即购买"):
        assert v.prevent("browser_click", {"selector":label}, request)
    assert not v.prevent("browser_read_page", {}, request)
    with pytest.raises(PlannerError, match="购物页面异常"):
        asyncio.run(v.verify(SimpleNamespace(plan_board={}),request,"已加入购物车",[],[],{}))


def test_crop_replay(tmp_path, monkeypatch):
    from PIL import Image
    from test_cloud_e2e import _await_run

    app = paired(tmp_path, monkeypatch)
    c = app.state.container
    c.runner.planner = ScriptedPlanner([PlannerDecision(kind="done", content="收到裁剪图")])
    data = io.BytesIO()
    Image.new("RGB",(32,32),"green").crop((0,0,16,16)).save(data,format="PNG")
    with TestClient(app, base_url=ORIGIN) as pc:
        phone = mobile(app)
        phone.portal = pc.portal
        desktop(pc, phone)
        url = BASE+"/uploads?chat_id="+T+"&upload_id=crop-one"
        files = {"file":("crop.png",data.getvalue(),"image/png")}
        assert pc.post(url,files=files).is_success
        aid = pc.post(url,files=files).json()["id"]
        msg = dict(text="核对裁剪图",attachments=[aid],client_message_id="crop-turn")
        assert pc.post(CHAT+"/messages",json=msg).is_success
        receipt = pc.get(CHAT+"/receipts/crop-turn").json()
        _await_run(c,receipt["run_id"])
        replay = pc.post(CHAT+"/messages",json=msg).json()
        assert replay["replayed"] and replay["run_id"]==receipt["run_id"]
        assert len(c.db.list_artifacts())==1
        assert len([m for m in c.db.list_messages(T) if m["role"]=="user"])==1
        assert phone.get("/api/uploads/"+aid).content==data.getvalue()
        phone.close()


def test_parallel_devices(tmp_path):
    c = _make_test_app(tmp_path).state.container
    hub = c.phone_bridge
    seen = []

    class Device:
        def __init__(self, key):
            self.key = key
            hub.register(self, dict(binding=key,device_id="same",platform="android",accessibility_enabled=True))
            self.rid = c.db.submit_message(T, "bot-guide", "test", {}, None, key, target=key)["run_id"]

        async def send_json(self, data):
            seen.append((self.key,data["command_text"]))
            await asyncio.sleep(0)
            for state in ("accepted","running","succeeded"):
                hub.resolve_phone_response(self,data["command_id"],{"status":state})

        async def send(self):
            return await hub.dispatch_phone_command(self.key,"",timeout=1,run_id=self.rid)

    async def exercise():
        a, b = Device("a"), Device("b")
        for _ in range(20):
            replies = await asyncio.gather(a.send(),b.send())
            assert all(r["ok"] for r in replies)
        hub.unregister(a)
        assert (await a.send())["code"]=="phone_offline"
        assert len(seen)==40 and all(source==target for source,target in seen)

    asyncio.run(exercise())


def test_approval_race(tmp_path,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from test_cloud_e2e import _await_run
    app = paired(tmp_path,monkeypatch)
    c = app.state.container
    c.runner.planner = ScriptedPlanner([_call("email_send"),PlannerDecision(kind="done",content="未发送邮件")])
    with TestClient(app,base_url=ORIGIN) as pc:
        phone = mobile(app)
        phone.portal = pc.portal
        desktop(pc,phone)
        rid = phone.post(PHONE+"/messages",json=dict(text="审批邮件",client_message_id="approval")).json()["run_id"]
        _await_run(c,rid,"waiting_approval")
        card = c.db.list_pending_approvals()[0]
        path = CHAT+"/requests/"+card["id"]+"."
        denied = {"value":{"approved":False}}
        assert pc.post(path+"0",json=denied).status_code==409
        with ThreadPoolExecutor(2) as pool:
            one = pool.submit(pc.post,path+str(card["revision"]),json=denied)
            two = pool.submit(phone.post,"/api/approvals/"+card["id"]+"/resolve",
                              json=dict(decision="rejected",revision=card["revision"]))
            assert two.result().is_success and one.result().status_code in (200,409)
        _await_run(c,rid)
        assert sum(e["type"]=="approval.resolved" for e in c.db.list_events_after(0))==1
        assert not pc.get(CHAT+"/status").json()["requests"]
        assert not c.db.list_pending_approvals()
        phone.close()


def test_control_boundaries():
    import pytest
    from app.zivora_compat import desktop_input
    for x in (0,319):
        for y in (0,239):
            assert desktop_input(dict(action="left_click",x=x,y=y),320,240)==dict(action="click",nx=x/320,ny=y/240)
    for x,y in ((-1,0),(0,-1),(320,0),(0,240)):
        with pytest.raises(ValueError):
            desktop_input(dict(action="left_click",x=x,y=y),320,240)
    for key in ("left","right","up","down"):
        assert desktop_input(dict(action="key",text=key),320,240)["key"]=="Arrow"+key.title()
    assert desktop_input(dict(action="scroll",direction="down"),320,240)["dy"]>0

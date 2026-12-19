from test_cloud_e2e import _make_test_app, _await_run, _call, TestClient, ScriptedPlanner
import asyncio

T = "thread-bot-guide"


def test_two_step_receipt_and_stale_steer(tmp_path):
    app = _make_test_app(tmp_path)
    c = app.state.container
    c.runner.planner = ScriptedPlanner([_call("email_send")])
    with TestClient(app) as api:
        def upload(data):
            return api.post(f"/api/uploads?thread_id={T}&upload_id=u1", files={"file": ("a.txt", data)})
        aid = upload(b"abc").json()["id"]
        assert upload(b"abc").json()["id"] == aid
        assert upload(b"def").status_code == 409
        assert len(c.db.list_artifacts()) == 1
        url = f"/api/threads/{T}"
        body = dict(text="审批邮件", attachments=[aid], client_message_id="one")
        rid = api.post(url+"/messages", json=body).json()["run_id"]
        _await_run(c, rid, "waiting_approval")
        assert api.get(url+"/receipts/one").json()["run_id"] == rid
        assert api.get(url+"/receipts/no").json() == {"message_id": None}
        assert api.post(url+"/messages", json=body).json()["replayed"]
        assert api.post(url+"/messages", json=dict(body, text="other")).status_code == 409
        steer = dict(text="补充", client_message_id="two", intent="steer", expected_run_id=rid)
        assert api.post(url+"/messages", json=steer).json()["mode"] == "steered"
        api.post("/api/runs/"+rid+"/cancel")
        assert api.post(url+"/messages", json=steer).json()["replayed"]
        assert api.post(url+"/messages", json=dict(steer, client_message_id="three")).json()["detail"] == "stale_run"
        assert len([m for m in c.db.list_messages(T) if m["role"] == "user"]) == 2


def test_phone_binding(tmp_path):
    c = _make_test_app(tmp_path).state.container
    hub = c.phone_bridge
    seen = []

    class Phone:
        async def send_json(self, msg):
            seen.append(self)
            for status in ("accepted", "running", "succeeded"):
                hub.resolve_phone_response(self, msg["command_id"], {"status": status})

    a, b = Phone(), Phone()
    for ws, key in [(a,"a"), (b,"b")]:
        hub.register(ws, dict(device_id="same", binding=key, platform="android", accessibility_enabled=True))
    rid = c.db.submit_message(T,"bot-guide","test",{},None,"test",target="a")["run_id"]

    async def check():
        assert (await hub.dispatch_phone_command("test", ""))["code"] == "ambiguous_device"
        for _ in range(20):
            assert (await hub.dispatch_phone_command("test", "", run_id=rid))["ok"]
        hub.unregister(a)
        assert (await hub.dispatch_phone_command("test", "", run_id=rid))["code"] == "phone_offline"
        assert seen == [a] * 20
    asyncio.run(check())


def test_revision(tmp_path):
    app = _make_test_app(tmp_path)
    with TestClient(app) as api:
        url = "/api/bots/bot-guide"
        look = dict(family="ocean",avatar_id="jelly",body_color="#aaaaff",eye_color="#001122")
        payload = dict(appearance=look, expected_revision=0)
        assert api.patch(url,json=payload).json()["bot"]["appearance_revision"] == 1
        assert api.patch(url,json=payload).status_code == 409
        assert api.patch(url,json={"name":"old"}).json()["bot"]["appearance"]["avatar_id"] == "jelly"
        assert api.patch(url,json=dict(appearance=None,expected_revision=1)).json()["bot"]["appearance"] is None

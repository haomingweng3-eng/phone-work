"""Build into a new private directory. Do not commit the generated distribution."""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

REV = "d7344c702843ea3df54015dc61e1782e0a2081da"
src, out, origin = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
if not re.fullmatch(r"https://[a-z0-9.-]+(:[0-9]+)?", origin):
    raise SystemExit("Expected HTTPS origin")
def git(*args):
    return subprocess.check_output(["git","-C",str(src),*args])

if git("rev-parse","HEAD").decode().strip() != REV:
    raise SystemExit("Unexpected upstream")
tree = git("ls-tree","-r","-z",REV,"web/grok").split(b"\0")
out.mkdir(parents=True)
manifest = {}
for entry in tree:
    if not entry:
        continue
    header, raw_path = entry.split(b"\t",1)
    mode, typ, sha = header.split()
    path = raw_path.decode()
    if typ != b"blob" or mode not in (b"100644",b"100755"):
        raise SystemExit(path)
    data = (src/path).read_bytes()
    if hashlib.sha1(b"blob %d\0"%len(data)+data).hexdigest().encode()!=sha:
        lf = data.replace(b"\r\n",b"\n")
        data = lf if hashlib.sha1(b"blob %d\0"%len(lf)+lf).hexdigest().encode()==sha else git("cat-file","blob",sha.decode())
        if (src/path).read_bytes().replace(b"\r\n",b"\n") != data.replace(b"\r\n",b"\n"):
            raise SystemExit("Modified input: "+path)
    # Standalone HTML shells use their own demo auth.
    if path.endswith(".html") and path != "web/grok/index.html":
        continue
    dest = out / Path(path).relative_to("web/grok")
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(data)
    manifest[path] = hashlib.sha256(data).hexdigest()
out.with_suffix(".manifest.json").write_text(json.dumps({"revision":REV,"patch":3,"files":manifest},indent=2))
(out/"phonework.js").write_bytes(Path(__file__).with_name("phonework.js").read_bytes())

def patch(name, changes):
    path = out/name
    text = path.read_text(encoding="utf8")
    for before,after in changes:
        if isinstance(before,tuple):
            start,end = before
            a = text.index(start)
            before = text[a:text.index(end,a+len(start))]
        if before not in text:
            raise SystemExit("Missing patch target: "+str(before))
        text = text.replace(before,after)
    path.write_text(text,encoding="utf8")

patch("index.html",[
    ("ws://127.0.0.1:19863",origin.replace("https:","wss:")),
    ("data: blob: https:","data: blob:"),
    ('<script src="./motion/open-bot','<script src="./phonework.js"></script><script src="./motion/open-bot'),
])
patch("orca-adapter.js",[
    ("          switch (type) {\n            case 'snapshot':", """          switch (type) {
            case 'progress':
              if (phonework.runs.get(current.chatId) === data.run_id && !current.requests.size && data.progress)
                setActivity(current, 'working', mapActivity('working','set_status',{text:data.progress}));
              break;
            case 'snapshot':"""),
    ("answer = { approved: choice !== 'deny', remember: choice === 'always' };",
     """answer = { approved: choice !== 'deny', remember: choice === 'always' };
        if (answer.approved && pending.request.data?.mail) {
          if (!await phonework.reviewMail(pending.request.data.mail)) return null;
          answer.reviewed = pending.request.id;
        }"""),

    ("    presentWorkspace.disconnect();","    presentWorkspace.disconnect(); if (!watched && firstChat?.id) void watch(firstChat.id, firstChat.id);"),
    (("  const service =", "  const themeKey"),"  const service = location.origin;\n"),
    (("  const retiredTitles =", "  const colors"),"  const retiredTitles = /^$/;\n"),
    (("  const handset =", "  const mobileView"),"  const handset = false;\n"),
    (("  // The paired phone", "  let account;"),""),
    ("endpoint.searchParams.set('token', token);",""),
    ("{ token, chat_id:", "{ chat_id:"),
    ("return new URL(path, service);","const u=new URL(path,service); if(!u.pathname.startsWith('/api/')) throw Error(); u.pathname='/zivora-api/'+u.pathname.slice(5); return u;"),
    (("    const headers = new Headers();","  function showConnectionError"),
     """    if(path==='/api/uploads') {
      const tid=watched?.chatId;
      if(!tid) throw Error('请先选择会话');
      path+='?chat_id='+encodeURIComponent(tid)+'&upload_id='+encodeURIComponent(body.uploadId||crypto.randomUUID());
    }
    return phonework.request(url(path),method,body)
  }

"""),
    (("      let response = token", "      account = await response.json();"),"      const response = await phonework.login();\n"),
    (("    item('置顶',", "    if (chatId) item('删除此会话'"),""),
    (("    if (chatId) item('删除此会话'", "    document.body.appendChild(menu);"),""),
    (("    add('模板市场'", "    menu.append(toggle,dock);"),
     "    const logout=add('退出登录','#'); logout.onclick=e=>{e.preventDefault();void phonework.logout()};\n"),
    ("    menu.append(toggle,dock);","    const find=add('搜索消息','#'); find.onclick=e=>{e.preventDefault();phonework.search()}; menu.append(toggle,dock);"),
    ("img.src = '/api/collection/images/'","img.src = '/zivora-api/collection/images/'"),
    ("if (clientNonce && crypto.subtle && (linked || agent.chat.member_ids?.length || agent.chat.is_group || !attachments.length))","if (clientNonce && crypto.subtle)"),
    ("if (clientNonce && crypto.subtle)", "if (crypto.subtle)"),
    ("pending.receipt = await receiptId(clientNonce);","pending.receipt = await receiptId(clientNonce||crypto.randomUUID());"),
    ("form.append('file', crop);","form.append('file', crop); form.uploadId = await receiptId('crop:'+(clientNonce||crypto.randomUUID()));"),
    # Phone Work creates the primary thread atomically with the bot.
    (("      const chat = await json('/api/chats', 'POST', {\n        title: bot.name,",
      "      return { agent: toAgent(chat.id, chat.title, chat, bot), transcript: [] };"),
     """      const chat = { id: bot.thread_id || 'thread-'+bot.id, bot_id: bot.id,
        kind: 'bot', title: bot.name, activity: 'idle', updated_at: bot.updated_at };
"""),
    ("const named = chats.filter(chat => chat.title?.trim()", """const primary = new Map(chats.filter(c=>c.kind==='bot').map(c=>[c.bot_id,c]));
    // NULL means no message row. An empty preview can still be an attachment.
    const redundant = c => c.kind==='quick' && c.preview===null && c.activity==='idle' &&
      !c.pinned && !c.project_id && !c.proactive_unread && primary.get(c.bot_id)?.title===c.title &&
      c.id!==watched?.chatId && c.id!==new URLSearchParams(location.search).get('chat') &&
      !Object.keys(localStorage).some(k=>k.startsWith('pw.pending.') && k.includes('.'+c.id+'.'));
    const named = chats.filter(chat => !redundant(chat) && chat.title?.trim()"""),
    ("const included = new Set(chats.map", "for(const b of bots) phonework.bots.set(b.id,b); const included = new Set(chats.map"),
    ("function restoreWork(current, status) {","function restoreWork(current, status) { phonework.runs.set(current.chatId,status.run_id);"),
    ("if(handset) localStorage.setItem('zivora.active.'+account.user.id,chatId);",
     "const restored=new URL(location.href); restored.searchParams.set('chat',chatId); history.replaceState(null,'',restored);"),
    ("if(look) window.zivoraDesktop.save(bot.id,look);","phonework.bots.set(bot.id,bot);"),
    ("'POST', profile(args)", "'POST', {...profile(args),...(look?{appearance:phonework.appearance(look)}:{})}"),
    ("{ instructions: args.description, specialty: args.description.slice(0, 180) }", "{ instructions: args.description }"),
])
patch("orca-screen.js", [
    ("{ type: 'input', action, ...payload }","{ type: 'input', action, frame_id:view.meta?.frame_id, ...payload }"),
    ("if (packet.type === 'error' && mode === 'control') {","if (packet.type === 'error' && mode === 'control') { if(packet.message) { view.feedback.textContent=packet.message; view.resume.disabled=false; return; }"),
    ("view.press = { id: event.pointerId, start, x: event.clientX, y: event.clientY };",
     """view.press = { id: event.pointerId, start, x: event.clientX, y: event.clientY, lastT: performance.now(), points: [] };
    });
    canvas.addEventListener('pointermove', event => {
      const press = view.press;
      if (press?.id !== event.pointerId || press.points.length >= 75) return;
      const now = performance.now();
      if (now - press.lastT < 16) return;
      const cur = point(view, event, true);
      if (!cur) return;
      press.points.push([cur.x, cur.y, Math.max(5, Math.min(120, Math.round(now - press.lastT)))]);
      press.lastT = now;"""),
    ("if (drag) input(view, 'left_click_drag', { startX: press.start.x, startY: press.start.y, ...end });",
     "if (drag) input(view, 'left_click_drag', { startX: press.start.x, startY: press.start.y, ...end, points: press.points });"),
])
patch("zivora.js",[
    ("const saved=read(prefix+botId);","const saved=phonework.bots.get(botId)?.appearance;"),
    ("if(saved) return saved;","if(saved) return {...saved,expression:saved.expression==='happy'?'smile':saved.expression==='calm'?'wink':'plain',speed:1};"),
    ("function save(botId,look) {localStorage.setItem(prefix+botId,JSON.stringify(look))}","function save(botId,look) {return phonework.save(botId,look)}"),
    ("()=>{save(botId,body.look);dialog.close()}","async()=>{try{await save(botId,body.look);dialog.close()}catch(e){alert(e.message)}}"),
    ("socket=new WebSocket('ws://127.0.0.1:19863');","return;"),
])

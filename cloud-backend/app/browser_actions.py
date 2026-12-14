"""Read-only observations and handoff-locked actions shared by browser surfaces."""
import asyncio
import base64
import contextlib
import io
import json
import re
import time
from collections import deque
from urllib.parse import urlsplit

from PIL import Image, ImageDraw, ImageFont

ROOTS = r"""
const roots=[];
function walk(root,x=0,y=0,depth=0) {
 if (!root || depth>10 || roots.length>=128) return;
 roots.push({root,x,y});
 for(const e of root.querySelectorAll('*')){
   if(e.shadowRoot) walk(e.shadowRoot,x,y,depth+1);
   if(e.tagName==='IFRAME' && e.contentDocument){
     const r=e.getBoundingClientRect();
     walk(e.contentDocument,x+r.left+e.clientLeft,y+r.top+e.clientTop,depth+1);
   }
 }
}
walk(document);
const all=s=>roots.flatMap(({root})=>Array.from(root.querySelectorAll(s)));
const text=e=>(e.innerText||e.textContent||'').trim();
const find=s=>typeof s==='object'?roots[s.root]?.root.querySelectorAll('*')[s.index]:all(s)[0];
"""
READ_PAGE_JS = r"""(maxChars)=>{""" + ROOTS + r"""
const items=[],texts=[];
for(const [k,{root,x,y}] of roots.entries()){
 if(root.body) texts.push(root.body.innerText);
 else texts.push(...Array.from(root.children,e=>e.innerText||''));
 for(const [index,e] of root.querySelectorAll('*').entries()){
   const tag=e.localName, type=e.type||'', role=e.getAttribute('role')||'';
   const editable=e.isContentEditable||role==='textbox';
   const input=['input','textarea'].includes(tag)||editable;
   if(!input && !e.matches('a,button,select,summary,canvas,[onclick],[tabindex],[role=button],[role=tab],[role=menuitem],[role=combobox],[role=radio],[role=option],[role=checkbox],[role=link]') &&
       !(e.matches('div,span,li') && e.children.length<3 && getComputedStyle(e).cursor==='pointer'))continue;
   const r=e.getBoundingClientRect();
   if(!r.width || !r.height || getComputedStyle(e).visibility==='hidden')continue;
   const gx=Math.round(x+r.left+r.width/2),gy=Math.round(y+r.top+r.height/2);
   const visible=gx>=0 && gy>=0 && gx<innerWidth && gy<innerHeight;
   const secret=/password|one-time-code|cc-number|cc-csc/i.test(type+' '+e.autocomplete);
   const label=(e.getAttribute('aria-label')||e.labels?.[0]?.innerText||e.innerText||e.title||
       e.placeholder||e.name||(['submit','button'].includes(type)?e.value:'')||'').trim().replace(/\s+/g,' ').slice(0,100);
   items.push({tag:editable?'editor':tag,type:type||role,role,label,visible,
    selector:e.id?'#'+CSS.escape(e.id):'',root:k,index,disabled:!!e.disabled||e.getAttribute('aria-disabled')==='true',
    checked:!!e.checked||e.getAttribute('aria-checked')==='true', value:secret?'***':String(e.value??'').slice(0,160),
    x:gx,y:gy,w:Math.round(r.width),h:Math.round(r.height),
    rank:(visible?0:4)+(input?0:tag==='button'||tag==='a'||role==='button'?1:2)});
 }
}
const elements=items.sort((a,b)=>a.rank-b.rank).slice(0,160);
elements.forEach((e,i)=>{e.id=i+1;delete e.rank});
return {url:location.href,stamp:performance.timeOrigin,title:document.title,
 text:texts.join('\n').replace(/\n{3,}/g,'\n\n').slice(0,maxChars),elements,
 challenge:all('img,canvas,iframe').filter(e=>e.offsetWidth>=40 && e.offsetHeight>=32)
 .map(e=>[e.id,e.className,e.alt,e.title].join(' ')).join(' ').slice(0,1500)};
}"""

EXTRACT = {
    "tables": """return all('table,[role=table],[role=grid]').slice(0,60).map(t=>{
      const rows=Array.from(t.querySelectorAll('tr,[role=row]')).slice(0,2000);
      const cells=r=>Array.from(r.querySelectorAll('th,td,[role=cell],[role=gridcell],[role=columnheader]'),e=>text(e).slice(0,1000));
      const headers=rows[0]?.querySelector('th,[role=columnheader]')?cells(rows.shift()):[];
      return {headers,rows:rows.map(cells)};
    })""",
    "links": """return all('a[href]').filter(e=>/^https?:/.test(e.href)).slice(0,1000)
        .map(e=>({text:text(e).slice(0,240),url:e.href}))""",
}


def readonly(expr):
    # Compile a small grammar. No part of an arbitrary script is executed.
    expr = expr.strip()
    if expr in ("document.title", "document.body.innerText", "document.body.textContent", "location.href"):
        return "return " + expr
    m = re.fullmatch(r"""document\.querySelector(All)?\((['"])(.{1,500}?)\2\)\.(length|textContent|innerText|href|title|ariaLabel)""", expr)
    if not m or bool(m[1]) != (m[4] == "length"):
        raise ValueError("只允许 document.title、document.body.innerText、document.querySelector('CSS').textContent 或 querySelectorAll(...).length 等只读查询")
    return "return all(" + json.dumps(m[3]) + ")" + ("" if m[1] else "[0]?") + "." + m[4]


def marks(raw, elements):
    image = Image.open(io.BytesIO(raw)).convert("RGB")
    draw = ImageDraw.Draw(image, "RGBA")
    font = ImageFont.load_default(size=14)
    for e in elements[:60]:
        if not e["visible"]:
            continue
        x, y = max(0,e["x"]-e["w"]//2), max(0,e["y"]-e["h"]//2)
        draw.rectangle((x,y,x+e["w"],y+e["h"]), outline=(255,15,15,210), width=2)
        label = f"[{e['id']}]"
        y = y-17 if y>=17 else y
        draw.rectangle((x,y,x+draw.textlength(label,font=font)+5,y+16),fill="black")
        draw.text((x+2,y),label,font=font,fill="white")
    buf = io.BytesIO()
    image.save(buf,"JPEG",quality=88)
    return buf.getvalue()


class NetworkLog:
    def __init__(self):
        self.responses = deque(maxlen=20)

    def event(self, msg):
        p = msg.get("params", {})
        if msg.get("method") == "Page.frameNavigated" and not p.get("frame",{}).get("parentId"):
            self.responses.clear()
        if msg.get("method") != "Network.responseReceived" or p.get("type") not in ("XHR","Fetch"):
            return
        res = p["response"]
        if "json" not in res.get("mimeType","").lower():
            return
        url = urlsplit(res["url"])
        if url.scheme in ("http","https") and not re.search("token|password|cookie|secret|session|oauth|/login",url.path,re.I):
            self.responses.append((p["requestId"], {"url":url.scheme+"://"+url.netloc.split("@")[-1]+url.path,
                                                    "status":res["status"]}))

    async def extract(self, cdp):
        def clean(obj):
            if isinstance(obj, list):
                return [clean(x) for x in obj]
            if isinstance(obj, dict):
                return {k:clean(v) for k,v in obj.items()
                        if not re.search(r"cookie|token|password|passwd|pwd|secret|auth|session|api.?key|credential|csrf|signature",k,re.I)}
            if isinstance(obj,str):
                return re.sub(r"(?i)(?:Bearer\s+|(?:token|cookie|password|secret|session|api.?key)=)[^\s&]+|[\w-]{32,}", "***", obj)
            return obj

        await cdp.eval_json("document.readyState")
        for rid, item in list(self.responses):
            if "body" in item:
                continue
            with contextlib.suppress(Exception):
                res = await cdp.send("Network.getResponseBody", {"requestId":rid})
                body = res["body"]
                val = json.loads(base64.b64decode(body) if res.get("base64Encoded") else body)
                item["body"] = json.dumps(clean(val),ensure_ascii=False).encode()[:4096].decode(errors="ignore")
        return [item for _,item in self.responses if "body" in item]


async def enrich_ax(cdp, elements):
    tree = await cdp.send("Accessibility.getFullAXTree")
    roles = {"button","link","textbox","combobox","checkbox","radio","tab","menuitem","searchbox"}
    remaining = {e["id"]:e for e in elements}
    queries = 0
    for node in tree["nodes"]:
        role = node.get("role",{}).get("value")
        backend = node.get("backendDOMNodeId")
        if not remaining or role not in roles or not backend:
            continue
        name = str(node.get("name",{}).get("value",""))
        matches = [e for e in remaining.values() if name and e["label"]==name]
        if len(matches)!=1:
            if queries >= 40:
                continue
            queries += 1
            try:
                quad = (await cdp.send("DOM.getBoxModel",{"backendNodeId":backend}))["model"]["border"]
                matches = [e for e in remaining.values() if abs(e["x"]-(quad[0]+quad[4])/2)<3
                           and abs(e["y"]-(quad[1]+quad[5])/2)<3]
            except Exception:
                continue
        if len(matches)==1:
            e = remaining.pop(matches[0]["id"])
            e.update(role=role,backendDOMNodeId=backend,label=name[:100] or e["label"])
            if not e["value"] and e["type"]!="password":
                e["value"] = str(node.get("value",{}).get("value",""))[:160]


class BrowserActions:
    _observation = None

    async def _js(self, expression):
        if self._cdp:
            return await self._cdp.eval_json(expression)
        return await self._page.evaluate(expression)

    async def _observe(self, run_id, max_chars):
        page = await self._js(f"({READ_PAGE_JS})({int(max_chars)})")
        if not isinstance(page,dict):
            self._observation = None
            return {"text":"","elements":[]}
        self._observation = (run_id,self.surface_id,page["stamp"],page["elements"])
        if self._cdp and page["elements"]:
            with contextlib.suppress(Exception):
                await enrich_ax(self._cdp, page["elements"])
        return page

    async def _element(self, run_id, ident):
        cached = self._observation
        if cached and cached[:2]==(run_id,self.surface_id) and 1 <= int(ident) <= len(cached[3]):
            el = cached[3][int(ident)-1]
            valid = await self._js("(()=>{"+ROOTS+"const s="+json.dumps(el)+";"+"""
                const e=find(s), o=roots[s.root];
                if(!e || e.localName!==s.tag && s.tag!=='editor' || s.selector && !e.matches(s.selector)) return false;
                const r=e.getBoundingClientRect();
                return performance.timeOrigin==="""+json.dumps(cached[2])+""" &&
                  Math.abs(o.x+r.left+r.width/2-s.x)<2 && Math.abs(o.y+r.top+r.height/2-s.y)<2;
            })()""")
            if valid and el["visible"] and not el["disabled"]:
                return el
        raise ValueError("元素编号无效、不可见或页面已变更，请刷新 browser_read_page")

    async def agent_action_tool(self, run_id, name, args):
        async with self.handoff.agent_action(run_id):
            await self.ensure_started()
            cdp = self._cdp
            details = {}
            mode = str(args.get("mode",""))
            value = str(args.get("value",""))
            if name == "browser_press_key":
                key = str(args["key"])
                modifiers = args.get("modifiers") or []
                if cdp:
                    await cdp.press_key(key, modifiers)
                else:
                    await self._page.keyboard.press("+".join([*modifiers,key]))
            elif name == "browser_tabs":
                if not cdp:
                    raise ValueError("多标签页需要 CDP")
                result = await cdp.tabs(args["action"], str(args.get("target_id","")))
                await self._sync_meta()
                return result
            elif name == "browser_extract":
                if mode == "json_apis":
                    if not cdp:
                        raise ValueError("接口采集需要 CDP")
                    data = await cdp.network.extract(cdp)
                else:
                    query = readonly(args.get("expression","")) if mode=="eval_readonly" else EXTRACT[mode]
                    data = await self._js("(()=>{"+ROOTS+query+"})()")
                    if data is None:
                        raise ValueError("未找到元素或只读查询无结果")
                return {"ok":True,mode:data}
            elif name == "browser_wait":
                start = stable = time.monotonic()
                timeout = min(15,max(.1,float(args.get("timeout_sec",10))))
                last = None
                while True:
                    if mode=="seconds":
                        await asyncio.sleep(min(timeout,max(0,float(value or 1))))
                        break
                    checks = {"selector":"all(v).length>0","text":"roots.some(o=>(o.root.body?.innerText||o.root.textContent||'').includes(v))",
                              "network_idle":"document.readyState==='complete'?[document.documentElement.outerHTML.length,performance.getEntriesByType('resource').length]:null"}
                    state = await self._js("(()=>{"+ROOTS+"const v="+json.dumps(value)+";return "+checks[mode]+"})()")
                    now = time.monotonic()
                    if state!=last:
                        last,stable = state,now
                    if state and (mode!="network_idle" or now-stable>=.5):
                        break
                    if now-start>=timeout:
                        return {"ok":False,"error":"等待页面条件超时"}
                    await asyncio.sleep(.12)
            else:
                sel = str(args.get("selector_or_id",""))
                if sel.isdecimal():
                    sel = await self._element(run_id,sel)
                preamble = "(()=>{"+ROOTS+"const s="+json.dumps(sel)+";"
                if name == "browser_upload_file":
                    if not cdp:
                        raise ValueError("跨层文件上传需要 CDP")
                    find_file = preamble+"""const files=all('input[type=file]');
                        const e=s?find(s):(files.length===1?files[0]:null);
                        return files.includes(e)?e:null})()"""
                    obj = (await cdp.send("Runtime.evaluate",{"expression":find_file}))["result"]
                    if obj.get("subtype")!="node":
                        raise ValueError("未找到唯一文件输入框")
                    try:
                        await cdp.send("DOM.setFileInputFiles",{"files":[args["workspace_path"]],"objectId":obj["objectId"]})
                    finally:
                        await cdp.send("Runtime.releaseObject",{"objectId":obj["objectId"]})
                elif name == "browser_select_option":
                    status = await self._js(preamble+"const v="+json.dumps(value)+""";
                        const e=find(s);
                        if(!e || e.disabled)return false;
                        if(e.localName!=='select'){e.click();return 'custom'}
                        const opt=Array.from(e.options).find(o=>!o.disabled && (o.value===v||text(o)===v));
                        if(!opt)return false;
                        e.value=opt.value;
                        for(const t of ['input','change'])e.dispatchEvent(new Event(t,{bubbles:true}));
                        return {selected:text(opt),value:e.value,title:document.title}})()""")
                    if isinstance(status,dict):
                        details = {"selection":status}
                    if status=="custom":
                        await asyncio.sleep(.25)
                        status = await self._js("(()=>{"+ROOTS+"const v="+json.dumps(value)+""";
                            const e=all('[role=option],[role=menuitem],li').find(i=>i.getClientRects().length && text(i)===v);
                            if(e)e.click();return !!e})()""")
                    if not status:
                        raise ValueError("未找到元素或可选项")
                else:
                    raise ValueError("未知浏览器操作")
            await self._sync_meta()
            return {"ok":True,"url":self._last_url,"title":self._last_title,**details}

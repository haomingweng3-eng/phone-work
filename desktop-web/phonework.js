// Installed before the pinned adapter. Secrets live only in a same-origin HttpOnly session.
(() => {
  let csrf, pairing, user
  const bots = new Map(), runs = new Map()
  const pair = async () => {
    if (pairing) return pairing
    pairing = new Promise(resolve => {
      const ready = () => {
        const modal = document.createElement('dialog')
        modal.style.cssText = 'padding:30px;border:none;border-radius:20px;box-shadow:0 12px 60px #0002;color:#171717;background:white;font:15px/1.6 system-ui'
        modal.innerHTML = '<strong style="font-size:20px">连接个人工作站</strong><p>在手机设置中获取电脑配对码</p><input autofocus inputmode="numeric" maxlength="6" placeholder="6 位配对码" style="font:20px monospace;letter-spacing:4px;padding:10px;width:180px;border:1px solid #ccc;border-radius:10px"><button style="padding:11px 18px;margin-left:10px;background:black;color:white;border:0;border-radius:12px">连接</button><div role="alert"></div>'
        modal.oncancel = e => e.preventDefault()
        const button = modal.querySelector('button'), input = modal.querySelector('input')
        input.onkeydown = e => { if (e.key === 'Enter') button.click(); e.stopPropagation() }
        button.onclick = async () => {
          button.disabled = true
          try {
            const result = await fetch('/zivora-api/auth/pair',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code:input.value.trim()})})
            if (!result.ok) throw Error()
            modal.close(); modal.remove(); resolve()
          } catch { modal.lastChild.textContent = '连接失败，请检查配对码或稍后重试' }
          finally { button.disabled = false }
        }
        document.body.append(modal)
        modal.showModal()
      }
      if (document.body) ready()
      else document.addEventListener('DOMContentLoaded',ready,{once:true})
    }).finally(()=>{pairing=null})
    return pairing
  }
  // Retry only read-only startup calls. Never replay writes or pairing.
  async function readStation(url) {
    const delays = [600, 1600, 3500]
    for (let i = 0; ; i++) {
      try {
        const response = await fetch(url,{cache:'no-store',redirect:'error',signal:AbortSignal.timeout(6000)})
        if (![408,502,503,504].includes(response.status) || i === delays.length) return response
        await response.body?.cancel()
      } catch (error) {
        if (i === delays.length) throw error
      }
      await new Promise(resolve=>setTimeout(resolve,delays[i]))
    }
  }
  async function login() {
    let response = await readStation('/zivora-api/me')
    if (response.status === 401) {
      await pair()
      response = await readStation('/zivora-api/me')
    }
    if (!response.ok) throw Error('登录失败')
    user = await response.clone().json()
    csrf = user.csrf
    void recover()
    return response
  }
  // Only this session can read its unresolved submissions.
  const prefix = () => 'pw.pending.' + user.session_id + '.'
  async function cipher() {
    const secret = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(csrf))
    return crypto.subtle.importKey('raw', secret, 'AES-GCM', false, ['encrypt','decrypt'])
  }
  async function savePending(key,path,body) {
    const iv = crypto.getRandomValues(new Uint8Array(12))
    const bytes = new TextEncoder().encode(JSON.stringify({path,body}))
    const encrypted = await crypto.subtle.encrypt({name:'AES-GCM',iv},await cipher(),bytes)
    localStorage.setItem(key, JSON.stringify([[...iv],[...new Uint8Array(encrypted)]]))
  }
  async function recover() {
    for (const key of Object.keys(localStorage).filter(k=>k.startsWith(prefix()))) {
      try {
        const [iv,data] = JSON.parse(localStorage.getItem(key))
        const bytes = await crypto.subtle.decrypt({name:'AES-GCM',iv:new Uint8Array(iv)},await cipher(),new Uint8Array(data))
        const {path,body} = JSON.parse(new TextDecoder().decode(bytes))
        const check = await fetch(path.replace(/messages$/, 'receipts/'+encodeURIComponent(body.client_message_id)),{cache:'no-store'})
        if (!check.ok) continue
        const ack = await check.json()
        if (ack.message_id) localStorage.removeItem(key)
        else if (ack.message_id === null && confirm('工作站未收到这条消息，是否用原编号重试？\n'+body.text.slice(0,100))) {
          const result = await request(new URL(path,location.origin),'POST',body,true)
          if (!result.ok) alert('未重新发送，原消息已保留。请核对任务状态。')
        }
      } catch { /* Query failures never submit a task. */ }
    }
  }
  async function request(url, method, body, restoring=false) {
    const session = user.session_id
    let key
    const headers = new Headers()
    if (method !== 'GET') headers.set('X-CSRF-Token',csrf)
    if (method !== 'GET' && !(body instanceof FormData)) headers.set('Content-Type','application/json')
    const match = url.pathname.match(/^\/zivora-api\/chats\/([^/]+)\/(stop|messages)$/)
    if (match) {
      const run = runs.get(decodeURIComponent(match[1]))
      if (match[2] === 'stop') body = {run_id:run}
      else {
        body.client_message_id ||= crypto.randomUUID()
        if (!restoring && run && !body.intent) Object.assign(body,{intent:'steer',expected_run_id:run})
        key = prefix()+match[1]+'.'+body.client_message_id
        if (!restoring && !localStorage.getItem(key)) await savePending(key,url.pathname,body)
      }
    }
    if (session !== user.session_id) throw Error('会话已切换')
    const roster = method === 'GET' && ['/zivora-api/bots','/zivora-api/chats'].includes(url.pathname)
    const send = () => roster ? readStation(url) : fetch(url,{method,headers,redirect:'error',signal:AbortSignal.timeout(25000),
      body:body instanceof FormData ? body : JSON.stringify(body)})
    let result
    try { result = await send() }
    catch(e) {
      if (!(body instanceof FormData)) throw e
      result = await send()
    }
    if (key && result.ok && (await result.clone().json()).message_id) localStorage.removeItem(key)
    if (result.status === 401) {
      await login()
      if (roster) return readStation(url)
    }
    return result
  }
  function appearance(look) {
    const {avatar_id,body_color,eye_color,auto_eyes,energy,follow,expression} = look
    const family = ['bunny','cat','cloud','ghost','rocket'].includes(avatar_id) ? 'openbot' : 'ocean'
    return {avatar_id,family,body_color,eye_color,auto_eyes,energy:Math.min(1,energy??.8),follow,
      expression:expression==='smile'?'happy':expression==='wink'?'calm':'plain'}
  }
  async function save(id,look) {
    const bot = bots.get(id)
    if (!bot) throw Error('请刷新伙伴')
    const res = await request(new URL('/zivora-api/bots/'+encodeURIComponent(id),location.origin),'PATCH',
      {appearance:appearance(look),expected_revision:bot.appearance_revision})
    if (!res.ok) throw Error('外观已更改，请刷新核对')
    bots.set(id,await res.json())
    document.dispatchEvent(new Event('zivora-pet'))
  }
  async function logout(){
    const response = await request(new URL('/zivora-api/auth/logout',location.origin),'POST')
    if (response.ok) location.reload()
  }
  function search() {
    const dialog = document.createElement('dialog')
    const input = document.createElement('input')
    input.placeholder='搜索消息'
    input.maxLength=128
    const list=document.createElement('div')
    const button=(label,click)=>{
      const b=document.createElement('button')
      b.textContent=label
      b.style.cssText='display:block;text-align:left;padding:10px;white-space:pre-wrap'
      b.onclick=click
      return b
    }
    async function read(path) {
      const res=await fetch('/zivora-api/'+path,{cache:'no-store'})
      if(!res.ok) throw Error()
      return res.json()
    }
    let seq=0
    async function find(){
      const n=++seq
      list.replaceChildren()
      if(!input.value.trim()) return
      try {
        const {hits}=await read('search?q='+encodeURIComponent(input.value.trim()))
        if(n!==seq)return
        if(!hits.length)list.textContent='没有匹配的消息'
        for(const hit of hits) list.append(button((hit.thread_title||'聊天')+' · '+hit.snippet,async()=>{
          const current=++seq
          try {
            const {messages}=await read('chats/'+encodeURIComponent(hit.thread_id)+'/around/'+encodeURIComponent(hit.id))
            if(current!==seq)return
            list.replaceChildren(button('返回结果',find))
            let target
            for(const m of messages){
              const p=document.createElement(m.id===hit.id?'mark':'p')
              p.textContent=(m.role==='user'?'我':'伙伴')+' · '+m.content
              list.append(p)
              if(m.id===hit.id)target=p
            }
            const link=document.createElement('a')
            link.href='?chat='+encodeURIComponent(hit.thread_id)
            link.textContent='打开会话'
            list.prepend(link)
            target?.scrollIntoView({block:'center'})
          } catch {list.textContent='消息已不可用'}
        }))
      } catch {list.textContent='搜索失败，请重试'}
    }
    dialog.style.cssText='margin:auto;border-radius:16px;padding:20px;width:min(560px,90vw);max-height:75vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere'
    input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)void find()}
    dialog.append(button('关闭',()=>dialog.close()),input,button('搜索',find),list)
    dialog.onclose=()=>dialog.remove()
    document.body.append(dialog)
    dialog.showModal()
    input.focus()
  }
  function reviewMail(mail) {
    return new Promise(resolve=>{
      const dialog=document.createElement('dialog')
      dialog.style.cssText='margin:auto;padding:24px;border-radius:18px;width:min(540px,92vw);max-height:80vh;overflow:auto;overflow-wrap:anywhere;white-space:pre-wrap'
      const preview=document.createElement('div')
      preview.textContent=['收件人 '+mail.to,'抄送 '+(mail.cc||'无'),'主题 '+(mail.subject||'无主题'),
        '附件 '+(mail.files.join('、')||'无'),'',mail.body].join('\\n')
      dialog.append(preview)
      for (const [label,action] of [['取消','cancel'],['确认发送当前版本','send']]) {
        const button=document.createElement('button')
        button.textContent=label
        button.style.cssText='margin:16px 10px 0 0;padding:9px 15px;border:1px solid currentColor;border-radius:16px'
        button.onclick=()=>dialog.close(action)
        dialog.append(button)
      }
      dialog.onclose=()=>{dialog.remove();resolve(dialog.returnValue==='send')}
      document.body.append(dialog)
      dialog.showModal()
    })
  }
  window.phonework = {reviewMail,search,logout,login,request,bots,runs,save,appearance}
})()

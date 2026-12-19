const {chromium}=require('playwright')
const assert=require('node:assert/strict')
async function run(){
  const browser=await chromium.launch({channel:'chrome',headless:true})
  try{
    const base='http://127.0.0.1:18953'
    const page=await browser.newPage({viewport:{width:1280,height:800}})
    page.setDefaultTimeout(10000)
    async function until(fn){
      for(let i=0;i<65;i++) {
        if(await page.evaluate(fn)) return
        await page.waitForTimeout(100)
      }
      console.log(await page.evaluate(()=>[window.orcaRenderer?.activeChat(),[...window.phonework.runs]]))
      throw Error('timeout '+fn)
    }
    const bad=new Set(), failed=new Set()
    page.on("console",m=>{if(m.type()==="error") console.log(m.text().slice(0,190))})
    page.on('request',r=>{if(r.url().includes('/stream')) console.log('stream',new URL(r.url()).pathname)})
    page.on('pageerror',e=>console.log('page error',e.message.slice(0,180)))
    page.on('response',r=>{if(r.status()>=400) failed.add(r.status()+' '+new URL(r.url()).pathname)})
    const lost = new Set()
    await page.route('**/*',async r=>{
      const url=new URL(r.request().url())
      if(url.origin!==base||url.pathname.startsWith('/api/')||url.searchParams.has('token')){
        bad.add(url.origin+url.pathname)
        return r.abort()
      }
      if (!process.env.PW_S4 && !process.env.PW_ROSTER && r.request().method()==='POST' && /\/(messages|uploads)$/.test(url.pathname) && !lost.has(url.pathname)) {
        const committed = await r.fetch()
        assert.ok(committed.ok())
        lost.add(url.pathname)
        return r.abort()
      }
      return r.continue()
    })
    try{
      if (process.env.PW_DOCK) await page.addInitScript(() => {
        window.chrome.webview = new EventTarget()
        window.chrome.webview.postMessage = message => {
          window.previewEvent = message
          if (message.startsWith('link:')) window.chrome.webview.dispatchEvent(new MessageEvent('message',{data:'link-open'}))
        }
      })
      if (process.env.PW_DOCK) await page.addInitScript({content:require('fs').readFileSync('desktop-web/windows/window.js','utf8').replace('__STATION__',base)})
      await page.goto(base+'/grok/')
      await page.getByPlaceholder('6 位配对码').fill(require('fs').readFileSync(0,'utf8').trim())
      await page.getByRole('button',{name:'连接',exact:true}).click()
      await page.getByText('报名统计历史',{exact:false}).first().waitFor()
      await until(()=>window.orcaRenderer?.activeChat())
      if (process.env.PW_DOCK) {
        await page.evaluate(async()=>{const ui=window.orcaRenderer;const f=await ui.stage('sample.txt',new TextEncoder().encode('test-preview'));await ui.rpc.sendPrompt({agentId:ui.activeChat().id,clientNonce:'dock-test',prompt:'test',attachmentPaths:[f.path]})})
        await page.waitForTimeout(1200)
        await page.getByText('sample.txt',{exact:false}).first().click({timeout:3000})
        await page.waitForTimeout(800)
        const input=page.locator('[contenteditable=true]').first()
        await input.click({timeout:1500})
        await page.keyboard.type('draft')
        assert.equal(await input.innerText(),'draft')
        for(const width of [1280,1560,1000]){
          await page.setViewportSize({width,height:800})
          await page.waitForTimeout(300)
          const panel=page.locator('.sand-file-viewer__panel')
          const main=await page.locator('[data-shell-region=main]').boundingBox()
          const preview=await panel.boundingBox()
          assert.ok(main.width>400&&main.x+main.width<=preview.x+2)
          await page.getByLabel('关闭预览').first().click({trial:true,timeout:1700})
        }
        await page.getByLabel('关闭预览').first().click()
        await page.waitForTimeout(300)
        assert.equal(await input.innerText(),'draft')
        assert.equal(await page.locator('.sand-file-viewer__panel').count(),0)
        await page.evaluate(() => {
          const anchor = document.createElement('a')
          anchor.href = 'https://hk.trip.com/hotels/detail/?hotelId=123'
          anchor.textContent = 'Hotel test'
          anchor.style.cssText = 'position:fixed;top:80px;left:20px;z-index:999999'
          document.body.append(anchor)
        })
        await page.getByText('Hotel test').click()
        assert.equal(await page.evaluate(()=>window.previewEvent),'link:https://hk.trip.com/hotels/detail/?hotelId=123')
        assert.ok((await page.locator('#root').boundingBox()).width < 600)
        await page.getByText('sample.txt',{exact:false}).first().click()
        await page.waitForFunction(()=>window.previewEvent==='close-link')
        await page.getByLabel('关闭预览').first().click()
        assert.equal(await input.innerText(),'draft')
        console.log('PASS dock')
        return
      }
      if (process.env.PW_ROSTER) {
        const result=await page.evaluate(async()=>{
          const rpc=window.orcaRenderer.rpc
          const before=await rpc.listAgents()
          const {agent}=await rpc.createAgent({name:'Single',description:'fixture'})
          const after=await rpc.listAgents()
          return [before.filter(a=>a.name==='Twin').length,after.filter(a=>a.name==='Single').length,
            after.some(a=>a.id===agent.id)]
        })
        assert.deepEqual(result,[4,1,true])
        console.log('PASS roster: legacy duplicates, homonyms, empty attachment, pin and create')
        return
      }
      if (process.env.PW_S4) {
        const mobile=await browser.newContext({viewport:{width:390,height:844}})
        await mobile.addInitScript(()=>{
          localStorage.setItem('grokbot_cloud_url_v1',location.origin)
          localStorage.setItem('grokbot_cloud_token_v1','synthetic')
        })
        await mobile.route('**/*',r=>new URL(r.request().url()).origin===base?r.continue():r.abort())
        async function chat() {
          const p=await mobile.newPage()
          p.setDefaultTimeout(8000)
          await p.goto(base)
          await p.getByText('Guide',{exact:true}).first().click()
          return p
        }
        const p=await chat()
        await p.getByPlaceholder('询问 Guide').fill('制作 Excel，杭州收入120退款20，上海收入90退款10，先按收入汇总')
        const start=Date.now()
        await p.getByRole('button',{name:'发送',exact:true}).click()
        await page.getByText(/杭州收入/).first().waitFor()
        const delay=Date.now()-start
        assert.equal(await (await page.request.get(base+'/test/ready')).json(),true)
        await until(()=>window.phonework.runs.get(window.orcaRenderer.activeChat()?.id))
        await p.close()
        await page.evaluate(async()=>{
          const ui=window.orcaRenderer
          await ui.rpc.sendPrompt({agentId:ui.activeChat().id,clientNonce:'change-s4',prompt:'改为扣除退款后按城市统计净额',attachmentPaths:[]})
        })
        await page.request.post(base+'/test/release')
        await page.getByText(/杭州100元/).first().waitFor({timeout:20000})
        const reconnect=Date.now()
        const restored=await chat()
        await restored.getByText(/杭州100元/).first().waitFor()
        const elapsed=Date.now()-reconnect
        await restored.getByText(/net.xlsx/).first().waitFor()
        await restored.getByText('查看图表',{exact:true}).first().click()
        await restored.getByText('杭州',{exact:true}).first().click()
        await restored.getByText(/引用.*杭州/).first().waitFor()
        assert.deepEqual([...bad],[])
        console.log('PASS S4 cross UI ms',delay,elapsed)
        return
      }
      await page.evaluate(()=>window.phonework.search())
      const dialog=page.locator('dialog[open]').last()
      await dialog.locator('input').fill('报名')
      await dialog.locator('input').press('Enter')
      await dialog.getByText(/报名统计历史/).first().click()
      await dialog.locator('mark').waitFor()
      await dialog.getByText('关闭').click()
      console.log('ready',await page.evaluate(()=>window.orcaRenderer.activeChat().id))
      await page.evaluate(async()=>{
        const ui=window.orcaRenderer
        const file=await ui.stage('sample.txt',new TextEncoder().encode('a,b'))
        await ui.rpc.sendPrompt({agentId:ui.activeChat().id,clientNonce:'desktop-one',prompt:'核对报名',attachmentPaths:[file.path]})
      })
      await until(()=>window.phonework.runs.get(window.orcaRenderer.activeChat()?.id))
      await page.waitForTimeout(500)
      await page.reload({waitUntil:'domcontentloaded'})
      await until(()=>window.phonework.runs.get(window.orcaRenderer?.activeChat()?.id))
      if (process.env.PW_HANDOFF) {
        await until(async()=>{
          const ui=window.orcaRenderer
          return (await ui.request('/api/chats/'+ui.activeChat().id+'/status')).requests.some(r=>r.type==='Takeover')
        })
        for (const mode of ['watch','control']) {
          await page.evaluate(async mode=>{
            const ui=window.orcaRenderer
            const ws=await ui.openComputer(ui.activeChat().id,mode)
            await new Promise((resolve,reject)=>{
              const timer=setTimeout(()=>reject(Error('no '+mode+' response')),12000)
              let frame,clicked=false
              function done(){clearTimeout(timer);resolve();ws.close()}
              ws.onclose=()=>reject(Error('closed before '+mode))
              ws.onmessage=async({data})=>{
                if(typeof data!=='string'){
                  if(clicked) return
                  const bitmap=await createImageBitmap(data)
                  bitmap.close()
                  if(mode==='watch') return done()
                  clicked=true
                  ws.send(JSON.stringify({type:'input',action:'left_click',x:60,y:50,frame_id:frame.frame_id}))
                  return
                }
                const msg=JSON.parse(data)
                if(msg.type==='frame') frame=msg
                if(msg.type==='input_ack') ws.send(JSON.stringify({type:'done'}))
                if(msg.type==='handed_back') done()
                if(msg.type==='error') reject(Error(msg.message))
              }
            })
          },mode)
        }
        console.log('PASS original adapter watch, JPEG decode, click and verified handback')
      } else {
        await page.evaluate(async()=>{const ui=window.orcaRenderer;await ui.request('/api/chats/'+ui.activeChat().id+'/stop','POST')})
      }
      await page.setViewportSize({width:850,height:720})
      await until(()=>!Object.keys(localStorage).some(k=>k.startsWith('pw.pending.')))
      assert.equal(lost.size,2)
      assert.deepEqual([...bad],[])
      assert.deepEqual([...failed],['401 /zivora-api/me'])
      console.log('PASS desktop pair, history, upload, submit, restore and control')
    }finally{
      console.log([...bad],[...failed],(await page.locator('body').innerText()).slice(0,220))
      if(process.env.PW_SCREEN) await page.screenshot({path:process.env.PW_SCREEN})
    }
  }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})

import { useEffect, useRef, useState } from 'react'

export function freeze(img:HTMLImageElement) {
  if (!img.complete || !img.naturalWidth || !img.currentSrc) return
  const frame = document.createElement('canvas')
  frame.width = img.naturalWidth
  frame.height = img.naturalHeight
  const ctx = frame.getContext('2d')
  if (!ctx) return
  ctx.drawImage(img,0,0)
  return frame
}

function drawPin(ctx:CanvasRenderingContext2D, px:number, py:number, baseWidth:number) {
  const radius = Math.max(8, baseWidth / 80)
  const stroke = Math.max(2, baseWidth / 550)
  ctx.save()
  ctx.beginPath()
  ctx.arc(px, py, radius, 0, Math.PI * 2)
  ctx.strokeStyle = '#071520'
  ctx.lineWidth = stroke * 2
  ctx.stroke()
  ctx.strokeStyle = '#4ce6ff'
  ctx.lineWidth = stroke
  ctx.stroke()
  ctx.beginPath()
  ctx.arc(px, py, Math.max(2.5, radius / 4), 0, Math.PI * 2)
  ctx.fillStyle = '#4ce6ff'
  ctx.fill()
  ctx.restore()
}

export function FrameCrop({frame,cancel,attach}:{frame:HTMLCanvasElement,cancel:()=>void,attach:(file:File)=>void}) {
  const preview = useRef<HTMLCanvasElement>(null)
  const [box,set] = useState<number[]>([])
  const [pin,setPin] = useState<[number,number]|null>(null)
  const busy = useRef(false)
  const pointer = useRef<number|null>(null)
  const live = useRef(false)

  const [a,b,c,d] = box
  const hasBox = box.length === 4
  const x = hasBox ? Math.min(a,c) : 0
  const y = hasBox ? Math.min(b,d) : 0
  const w = hasBox ? Math.abs(c-a) : 0
  const h = hasBox ? Math.abs(d-b) : 0

  useEffect(()=>{
    live.current = true
    window.addEventListener('orientationchange',cancel)
    return ()=>{
      live.current = false
      window.removeEventListener('orientationchange',cancel)
    }
  },[frame,cancel])

  useEffect(()=>{
    const canvas = preview.current
    const ctx = canvas?.getContext('2d')
    if (!canvas || !ctx) return
    ctx.clearRect(0, 0, canvas.width, canvas.height)
    ctx.drawImage(frame, 0, 0)
    if (w > 0 && h > 0) {
      const rx = Math.floor(x * frame.width)
      const ry = Math.floor(y * frame.height)
      const rw = Math.min(frame.width, Math.ceil((x + w) * frame.width)) - rx
      const rh = Math.min(frame.height, Math.ceil((y + h) * frame.height)) - ry
      ctx.fillStyle = 'rgba(4,8,16,0.72)'
      ctx.fillRect(0, 0, frame.width, frame.height)
      ctx.drawImage(frame, rx, ry, rw, rh, rx, ry, rw, rh)
      ctx.strokeStyle = '#4ce6ff'
      ctx.lineWidth = Math.max(2, frame.width / 550)
      ctx.strokeRect(rx, ry, rw, rh)
      if (pin) drawPin(ctx, pin[0] * frame.width, pin[1] * frame.height, frame.width)
    }
  },[frame, x, y, w, h, pin])

  const point = (e:React.PointerEvent<HTMLCanvasElement>):[number,number] => {
    const r = e.currentTarget.getBoundingClientRect()
    const unit = (v:number)=>Math.max(0,Math.min(1,v))
    return [unit((e.clientX-r.left)/r.width),unit((e.clientY-r.top)/r.height)]
  }

  const submit = () => {
    if (busy.current || pointer.current !== null || !w || !h) return
    const out = document.createElement('canvas')
    const left = Math.floor(x*frame.width), top = Math.floor(y*frame.height)
    out.width = Math.min(frame.width,Math.ceil((x+w)*frame.width))-left
    out.height = Math.min(frame.height,Math.ceil((y+h)*frame.height))-top
    const ctx = out.getContext('2d')
    if (!ctx) return
    ctx.drawImage(frame,-left,-top)
    let filename = '框选-'+Date.now()+'.png'
    if (pin) {
      const px = pin[0] * frame.width - left
      const py = pin[1] * frame.height - top
      drawPin(ctx, px, py, frame.width)
      const relX = Math.round((px / Math.max(1, out.width)) * 1000)
      const relY = Math.round((py / Math.max(1, out.height)) * 1000)
      filename = `指屏-pin-${relX}-${relY}-${Date.now()}.png`
    }
    busy.current = true
    out.toBlob(blob=>{
      if (!live.current) return
      if (!blob) { busy.current=false; return }
      attach(new File([blob], filename, {type:'image/png'}))
    })
  }
  return <div role="dialog" aria-label="框选提问" className="absolute inset-0 z-50 flex flex-col items-center justify-center gap-4 bg-black px-3 text-white">
    <p className="text-center text-xs text-white/80">点击标记目标，或拖动框选区域（深色遮罩外不会加入对话）</p>
    <div className="relative">
      <canvas ref={preview} width={frame.width} height={frame.height} className="block max-w-[100vw] max-h-[65dvh] touch-none"
        onPointerDown={e=>{
          if (pointer.current !== null) return
          pointer.current=e.pointerId
          e.currentTarget.setPointerCapture(e.pointerId)
          setPin(null)
          const p = point(e)
          set([...p, ...p])
        }}
        onPointerMove={e=>{if(pointer.current===e.pointerId) set([a,b,...point(e)])}}
        onPointerUp={e=>{
          if(pointer.current!==e.pointerId) return
          pointer.current=null
          const end = point(e)
          const dxPx = Math.abs(end[0] - a) * frame.width
          const dyPx = Math.abs(end[1] - b) * frame.height
          if (Math.max(dxPx, dyPx) < 12) {
            const cw = Math.min(1, Math.max(600 / Math.max(1, frame.width), 0.45))
            const ch = Math.min(1, Math.max(360 / Math.max(1, frame.height), 0.45))
            const left = Math.min(1 - cw, Math.max(0, a - cw / 2))
            const top = Math.min(1 - ch, Math.max(0, b - ch / 2))
            setPin([a, b])
            set([left, top, left + cw, top + ch])
          } else {
            setPin(null)
            set([a, b, ...end])
          }
        }}
        onPointerCancel={()=>{pointer.current=null;setPin(null);set([])}} />
    </div>
    <div className="flex items-center gap-12 text-sm">
      <button type="button" onClick={cancel}>取消</button>
      <button type="button" className="font-semibold text-sky-300 disabled:opacity-40" disabled={!(w*frame.width>=2 && h*frame.height>=2)} onClick={submit}>
        {pin ? '加入标点截图' : '加入附件'}
      </button>
    </div>
  </div>
}

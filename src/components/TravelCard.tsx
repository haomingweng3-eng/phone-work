import { openHotelLink } from '../services/bridge'
const providers = {
  hotel: ['Trip.com', '查看全部酒店', 'hk.trip.com'],
  flight: ['Trip.com', '查询航班', 'www.trip.com'],
  rail: ['铁路 12306', '去 12306 查票', 'www.12306.cn'],
  map: ['高德地图', '打开地图', 'uri.amap.com'],
  weather: ['天气预报', '数据来源', 'open-meteo.com'],
} as const

function safe(value:unknown,host:string) {
  if(typeof value!=='string') return
  try {
    const u=new URL(value)
    if(u.protocol==='https:' && !u.username && !u.password && !u.port &&
      (host==='photo'?u.hostname.endsWith('.tripcdn.com'):u.hostname===host)) return u.href
  } catch { return }
}

export default function TravelCard({data,quote}:{data:Record<string,unknown>,quote:(s:string)=>void}) {
  const {title,detail,category,rows,checked}=data
  if(typeof title!=='string'||typeof detail!=='string'||typeof category!=='string'||
    !Object.prototype.hasOwnProperty.call(providers,category)||!Array.isArray(rows)) return null
  const [brand,action,host]=providers[category as keyof typeof providers]
  const source=safe(data.url,host)
  if(!source) return null
  const hotel=category==='hotel'
  return <section className="apple-card mt-3 w-full min-w-0 overflow-hidden rounded-2xl px-3.5 py-3">
    <div className="flex items-center justify-between text-[11px] font-semibold text-[#007aff]">
      <span>{brand}</span>
      {typeof checked==='string' && <span className="font-normal text-black/45">{checked} 查询</span>}
    </div>
    <div className="mt-1 text-[16px] font-semibold">{title}</div>
    <div className="mb-2 text-[11px] leading-5 text-black/55">{detail}</div>
    {rows.slice(0,7).map((r,i)=>{
      if(!r||typeof r.name!=='string'||typeof r.location!=='string')return null
      const photo=hotel && safe(r.image,'photo')
      const url=hotel && safe(r.url,host)
      const summary=[r.name,detail,typeof r.price==='number'?'查询时参考价 ¥'+r.price:''].filter(Boolean).join(' · ')
      const map='https://uri.amap.com/search?keyword='+encodeURIComponent(title+' '+r.name)
      return <article key={i} className="border-t border-black/5 py-2.5">
        <div className="flex gap-2.5" onClick={url?e=>openHotelLink(e,url,summary):undefined}>
          {photo&&<img loading="lazy" src={photo} referrerPolicy="no-referrer" alt="" className="h-[86px] w-[82px] shrink-0 rounded-xl object-cover"
            onError={e=>{e.currentTarget.hidden=true}} />}
          <div className="min-w-0 flex-1">
            <div className="text-[14px] font-semibold leading-5">{r.name}</div>
            <div className="mt-1 text-[12px] leading-4 text-black/55">{r.location}</div>
            {hotel&&<div className="mt-1 flex flex-wrap items-center justify-between gap-1">
              {typeof r.score==='string'&&r.score&&<span className="rounded-lg bg-blue-50 px-1.5 py-1 text-xs font-semibold text-blue-700">{r.score} 分</span>}
              {typeof r.price==='number'&&<strong className="text-[17px] text-[#e86524]">¥{r.price}<small className="ml-1 text-[10px] font-normal">参考价</small></strong>}
            </div>}
          </div>
        </div>
        {hotel&&typeof r.tax==='string'&&<div className="mt-1.5 text-right text-[11px] text-black/55">{r.tax}</div>}
        {hotel&&<div className="mt-2 flex items-center justify-between text-xs font-medium text-[#007aff]">
          <a href={map} rel="noreferrer" target="_blank">地图定位</a>
          <button onClick={()=>quote('请继续了解「'+r.name+'」 '+detail)}>继续问</button>
          {url&&<a className="rounded-full bg-[#007aff] px-3 py-2 text-white" href={url} onClick={e=>openHotelLink(e,url,summary)} rel="noreferrer" target="_blank">酒店详情</a>}
        </div>}
      </article>
    })}
    {hotel&&<p className="text-[11px] text-black/50">{rows.length?'价格及房态以详情页为准':'未取得实时报价，可到来源页查看'}</p>}
    <a className="mt-2 block rounded-xl bg-blue-50 py-2.5 text-center text-[13px] font-semibold text-[#007aff]" href={source} onClick={hotel?e=>openHotelLink(e,source,title+" · "+detail):undefined} target="_blank" rel="noreferrer">{action} {hotel?"›":"↗"}</a>
  </section>
}

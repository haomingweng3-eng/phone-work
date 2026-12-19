"""Public travel queries and provider links. No account or booking operations."""
import datetime as dt
import json
import re
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

import httpx
try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer

mcp = MCPServer("grokbot-travel")
SUGGEST = "https://m.ctrip.com/restapi/soa2/21881/json/gaHotelSearchEngine"
LIST = "https://hk.trip.com/hotels/list"


def parse_hotels(page, params, limit):
    chunks = re.finditer(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', page)
    blob = "".join(json.loads(m[1]) for m in chunks)
    _, _, tail = blob.partition('"initListData":')
    payload, _ = json.JSONDecoder().raw_decode(tail.lstrip())
    rows = {}
    for item in payload.get("hotelList") or []:
        info = item.get("hotelInfo") or {}
        key = str((info.get("summary") or {}).get("hotelId", ""))
        name = (info.get("nameInfo") or {}).get("name")
        if not name or not re.fullmatch(r"[0-9]+", key):
            continue
        pos = info.get("positionInfo") or {}
        if str(pos.get("cityId")) != str(params["city"]):
            continue
        prices = [room.get("priceInfo") or {} for room in item.get("roomInfo") or []]
        price = next((p for p in prices if p.get("currency")=="CNY" and
                      isinstance(p.get("price"), (float,int)) and p["price"]>0), None)
        if not price:
            continue
        image = str((info.get("hotelImages") or {}).get("url") or "")
        url = urlsplit(image)
        score = str((info.get("commentInfo") or {}).get("commentScore") or "")
        query = {k:v for k,v in params.items() if k not in ("city","zone","searchWord")}
        rows[key] = dict(name=name[:90], location=str(pos.get("positionDesc") or pos.get("address") or "")[:90],
                         price=price["price"], score=score if re.fullmatch(r"\d+(?:\.\d+)?",score) else "",
                         tax=str(price.get("priceExplanation") or "")[:85],
                         image=image if url.scheme=="https" and (url.hostname or "").endswith(".tripcdn.com") else "",
                         url="https://hk.trip.com/hotels/detail/?"+urlencode(dict(query,hotelId=key)))
        if len(rows)>=limit:
            break
    return list(rows.values())


async def read(client, url, params):
    async with client.stream("GET",url,params=params) as response:
        response.raise_for_status()
        raw = bytearray()
        async for part in response.aiter_bytes():
            raw.extend(part)
            if len(raw)>5_000_000:
                raise ValueError("response too large")
        return raw.decode("utf8")


@mcp.tool()
async def search_hotels(city: str, check_in: str, check_out: str, area: str="", adults: int=2, limit: int=4) -> dict:
    """按城市、入住退房日期 YYYY-MM-DD 查询一间房的酒店实时报价、评分、图片和详情链接。可选商圈。仅查询。"""
    start,end = map(dt.date.fromisoformat,(check_in,check_out))
    now = dt.datetime.now(ZoneInfo("Asia/Shanghai"))
    if start<now.date() or not 1 <= (end-start).days <= 30 or not 1<=adults<=8:
        raise ValueError("请确认入住日期、1–30 晚及 1–8 位成人")
    city = city.strip().removesuffix("市")
    if not 0<len(city)<=50 or len(area)>60:
        raise ValueError("请提供具体城市")
    async with httpx.AsyncClient(timeout=9,trust_env=False) as client:
        async def suggest(**query):
            data=json.loads(await read(client,SUGGEST,query))
            return data["Response"]["searchResults"]
        candidates=await suggest(keyword=city)
        cid=next((int(x["cityId"]) for x in candidates if x.get("type")=="City"
                  and city.casefold()==str(x.get("word","")).removesuffix("市").casefold()),None)
        if not cid:
            raise ValueError("未确认城市，请补充明确城市名称")
        params=dict(city=cid,checkin=start.isoformat(),checkout=end.isoformat(),curr="CNY",adult=adults)
        if area.strip():
            zones=await suggest(keyword=area.strip(),cityId=cid)
            zone=next((z for z in zones if z.get("type")=="Zone" and z.get("id")
                      and area.strip() in str(z.get("word")) and str(z.get("cityId",cid))==str(cid)),None)
            if zone:
                params.update(zone=int(zone["id"]),searchWord=zone["word"])
        url=LIST+("/searchresults" if "zone" in params else "")
        try:
            items=parse_hotels(await read(client,url,params),params,max(1,min(limit,6)))
        except (ValueError,httpx.HTTPError,KeyError):
            items=[]
        return dict(city=city,area=params.get("searchWord",""),check_in=check_in,check_out=check_out,
                    adults=adults,hotels=items,source=url+"?"+urlencode(params),
                    checked=now.strftime("%m-%d %H:%M"),note="仅供参考，以详情页为准。未返回区域时为全市结果。无报价时仅提供查询入口。")


@mcp.tool()
def flight_link(origin_code: str,destination_code: str,date: str,adults: int=1) -> dict:
    """按三字城市/机场代码和 YYYY-MM-DD 生成单程航班查询链接，不代表已查到航班或票价。"""
    a,b=origin_code.upper(),destination_code.upper()
    if not all(re.fullmatch("[A-Z]{3}",v) for v in (a,b)) or a==b or not 1<=adults<=9:
        raise ValueError("核对始发、目的地代码及人数")
    day=dt.date.fromisoformat(date).isoformat()
    return dict(title=f"{a} → {b}",detail=f"{day} · {adults} 位成人 · 单程",
                url="https://www.trip.com/flights/showfarefirst?"+urlencode(dict(dcity=a.lower(),acity=b.lower(),
                    ddate=day,triptype="ow",quantity=adults,curr="CNY",locale="zh-CN")))


@mcp.tool()
def map_link(city: str,keyword: str) -> dict:
    """生成高德地图景点、美食或地点搜索链接，不代表核实营业状态。"""
    if not all(0<len(v.strip())<=60 for v in (city,keyword)):
        raise ValueError("请提供城市和地点")
    return dict(title=keyword,detail=city,url="https://uri.amap.com/search?"+urlencode(dict(city=city,keyword=keyword)))


if __name__=="__main__":
    mcp.run(transport="stdio")

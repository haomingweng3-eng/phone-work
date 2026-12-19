import json
from app.cards import travel_card
from app.mcp_travel_server import parse_hotels, flight_link, map_link
from app.mcp_hub import McpHub


def test_hotels():
    info = dict(summary=dict(hotelId="123"), positionInfo=dict(cityId=17),
                nameInfo=dict(name="示例"), hotelImages=dict(url="https://bad.invalid/img"))
    row = dict(hotelInfo=info,roomInfo=[dict(priceInfo=dict(price=280,currency="CNY"))])
    rsc = json.dumps(dict(initListData=dict(hotelList=[row,row])),separators=(",",":"))
    page = "self.__next_f.push([1,"+json.dumps(rsc)+"])"
    hotels=parse_hotels(page,dict(city=17,checkin="2027-01-01"),4)
    assert len(hotels)==1 and not hotels[0]["image"]
    assert "hotelId=123" in hotels[0]["url"]
    assert not parse_hotels(page,dict(city=19),4)
    assert travel_card("mcp__travel__search_hotels",dict(city="杭州",adults=2,hotels=hotels,
                       check_in="a",check_out="b",source="demo"))["data"]["rows"]==hotels


def test_links(tmp_path):
    hub=McpHub(tmp_path/"mcp.json",tmp_path)
    assert any(s["id"]=="travel" and s["enabled"] for s in hub.list_servers())
    assert "dcity=hgh" in flight_link("HGH","PEK","2027-01-01")["url"]
    assert "%26" in map_link("杭州","ABC&DEF")["url"]
    assert not travel_card("mcp__travel__search_hotels","invalid")
    assert travel_card("mcp__weather__get_weather",dict(city="杭州",daily=dict(time=["2027-01-01"],
        temperature_2m_min=[0],temperature_2m_max=[10],precipitation_probability_max=[0])))["data"]["rows"]
    assert travel_card("mcp__12306__query_train_tickets",
        {"query":{"from":"杭州","to":"上海","date":"2027-01-01"},"trains":[]})["data"]["category"]=="rail"

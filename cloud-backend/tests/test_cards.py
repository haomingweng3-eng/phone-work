import hashlib
from types import SimpleNamespace
from app.cards import cards_for


def test_cards(tmp_path):
    raw = "城市,金额(元),年份\n甲,-2,2026\n乙,4,2026\n".encode()
    art = dict(id="a", name="a.csv", rel_path="a.csv", size_bytes=len(raw), version=2,
               sha256=hashlib.sha256(raw).hexdigest())
    db = SimpleNamespace(get_artifact=lambda aid: art if aid=="a" else None)
    path = tmp_path / "a.csv"
    path.write_bytes(raw)
    cards = cards_for(db, tmp_path, [art])
    assert [c["kind"] for c in cards] == ["result","file","comparison","chart"]
    assert cards[2]["data"]["units"] == ["","元",""]
    assert cards[3]["data"] == dict(column=1, labels=["甲","乙"], values=[-2,4],
        series=[dict(column=1,values=[-2,4]),dict(column=2,values=[2026,2026])])
    assert all(c["source_refs"] == ["a"] for c in cards)
    path.write_bytes(raw.replace(b"4", b"5"))
    assert len(cards_for(db, tmp_path, [art])) == 2
    art["rel_path"] = "../a.csv"
    assert len(cards_for(db, tmp_path, [art])) == 2
    assert not cards_for(db, tmp_path, [{"id":"gone"}])

def test_xlsx(tmp_path):
    from openpyxl import Workbook
    from datetime import date
    wb = Workbook()
    ws = wb.active
    ws.append(["日期","收入(元)","支出(元)","占比","缺值"])
    for day in [1,2]:
        ws.append([date(2026,1,day), day, -day, 0.15, None])
        ws.cell(day+1,4).number_format="0%"
    path = tmp_path/"a.xlsx"
    def run():
        raw=path.read_bytes()
        art=dict(id="a",name=path.name,rel_path=path.name,size_bytes=len(raw),version=1,
                 sha256=hashlib.sha256(raw).hexdigest())
        return cards_for(SimpleNamespace(get_artifact=lambda _:art),tmp_path,[art])
    wb.save(path)
    cards=run()
    assert cards[2]["data"]["rows"][0]==["2026-01-01","1","-1","15%",""]
    assert [v["column"] for v in cards[3]["data"]["series"]]==[1,2,3]
    ws["B2"]="=1+1"
    wb.save(path)
    assert len(run())==2
    path.write_bytes(b"broken")
    assert len(run())==2

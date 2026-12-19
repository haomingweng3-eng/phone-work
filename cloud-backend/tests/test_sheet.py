import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.tools import CloudToolExecutor


NEW = "from openpyxl import Workbook\nwb = Workbook()\n"
DROP = "wb.remove(wb.active)"


@pytest.mark.parametrize("code", [
    NEW + DROP + "\nwb.create_sheet('统计')\nwb.save(path)",
    "import openpyxl as xl\nbook = xl.Workbook()\nbook.remove(book.active)",
    "from openpyxl import Workbook as W\nw = W()\nw.remove(w.active)",
])
def test_fresh_default_sheet(code):
    assert not CloudToolExecutor.sensitive_intent("run_python", {"code": code})


@pytest.mark.parametrize("code", [
    DROP, "os.remove(path)", "wb = load_workbook(path)\n" + DROP,
    NEW + "wb = other\n" + DROP, NEW + "x = wb\nx.remove(x.active)",
    NEW + "wb.create_sheet()\n" + DROP, NEW + "wb.remove(other.active)",
    NEW + DROP + "\nos.remove(path)", NEW + DROP + "\npay()",
    NEW + "getattr(wb, 'remove')(wb.active)", NEW + DROP + "(",
    NEW + "if cond: wb = other\n" + DROP, NEW + DROP + "\n" + DROP,
    "from openpyxl import Workbook\nWorkbook = other\nwb = Workbook()\n" + DROP,
])
def test_keep_approval(code):
    assert CloudToolExecutor.sensitive_intent("run_python", {"code": code})


def test_check_remaining_arguments():
    for name in ("run_python", "browser_click", "mcp__tool"):
        assert CloudToolExecutor.sensitive_intent(name, {"code": NEW + DROP, "purpose": "付款"})
    assert CloudToolExecutor.sensitive_intent("browser_type", {"code": NEW + DROP})

@pytest.mark.parametrize("code", [
    NEW + "n=1\n" + DROP, NEW + "ws=wb.active; wb.remove(ws)",
    "xs=[1,2]; xs.remove(2)", "headers=['purchase','payment']",
])
def test_local_data(code):
    assert not CloudToolExecutor.sensitive_intent("run_python", {"code":code})


@pytest.mark.parametrize("code", [
    NEW+"ws=wb.active; ws=other; wb.remove(ws)", "x=[1];x=other;x.remove(1)",
    "headers=['payment']; purchase()", "headers=['payment']; os.remove('file')",
])
def test_unsafe_mixed(code):
    assert CloudToolExecutor.sensitive_intent("run_python", {"code":code})


def test_private_schema(monkeypatch):
    from app.tools import runtime_tools
    monkeypatch.setenv("GROKBOT_PRIVATE","1")
    assert "gb.search" not in str(runtime_tools())
    monkeypatch.delenv("GROKBOT_PRIVATE")
    assert "gb.search" in str(runtime_tools())


def test_benign_data_cleaning_does_not_trigger_approval():
    code = (
        "# 1. 删除重复行、删除缺失值和异常值\n"
        "removed_rows = 4\n"
        "note = f'清洗说明：共删除 {removed_rows} 条异常记录'\n"
        "print('remove outliers done')\n"
    )
    assert not CloudToolExecutor.sensitive_intent("run_python", {
        "code": code,
        "purpose": "清洗实验数据：删除重复行、缺失值和异常值并绘制对比图",
    })
    # Real file deletion or payment must still require approval!
    assert CloudToolExecutor.sensitive_intent("run_python", {
        "code": "import os\nos.remove('实验数据.xlsx')\n",
        "purpose": "清洗实验数据并删除重复行",
    })
    assert CloudToolExecutor.sensitive_intent("run_python", {
        "code": "print('ok')",
        "purpose": "删除原始文件",
    })

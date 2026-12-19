"""Bounded, read-only cards derived exclusively from immutable delivery records."""
import csv
import datetime as dt
import hashlib
import io
import math
import os
import re
import secrets
import zipfile
from itertools import islice
from zoneinfo import ZoneInfo

_UNIT_NUM = re.compile(
    r"^\s*([¥￥$€£])?\s*([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*"
    r"([%人次件元份台公里千克小时分钟天米个万亿度℃]*|[a-zA-Z]{1,4})\s*$"
)


def _ics_unescape(text: str) -> str:
    return text.replace("\\n", "\n").replace("\\N", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")


def calendar_card(raw: bytes, tz_name: str | None = None) -> dict | None:
    """Parse a single non-recurring UTC VEVENT from an .ics file into a bounded card payload."""
    if not 0 < len(raw) <= 65536:
        return None
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    unfolded = re.sub(r"\r?\n[ \t]", "", text)
    lines = [line.strip() for line in unfolded.splitlines() if line.strip()]
    if lines.count("BEGIN:VEVENT") != 1 or lines.count("END:VEVENT") != 1:
        return None
    in_event = False
    props: dict[str, str] = {}
    for line in lines:
        if line == "BEGIN:VEVENT":
            in_event = True
            continue
        if line == "END:VEVENT":
            in_event = False
            continue
        if not in_event:
            if line.upper().startswith("METHOD:"):
                return None
            continue
        if ":" not in line:
            continue
        key_part, val = line.split(":", 1)
        key = key_part.split(";", 1)[0].upper()
        if key in ("RRULE", "RDATE"):
            return None
        props[key] = val.strip()
    start_raw, end_raw, summary = props.get("DTSTART", ""), props.get("DTEND", ""), _ics_unescape(props.get("SUMMARY", "")).strip()
    if not (summary and re.fullmatch(r"\d{8}T\d{6}Z", start_raw) and re.fullmatch(r"\d{8}T\d{6}Z", end_raw)):
        return None
    try:
        start_utc = dt.datetime.strptime(start_raw, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
        end_utc = dt.datetime.strptime(end_raw, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
        zone = ZoneInfo(tz_name or os.getenv("GROKBOT_TIMEZONE", "Asia/Shanghai"))
    except Exception:
        return None
    mins = int((end_utc - start_utc).total_seconds() // 60)
    if (end_utc - start_utc).total_seconds() % 60 != 0 or mins < 1 or mins > 1440:
        return None
    start_local = start_utc.astimezone(zone)
    start_min = start_local.hour * 60 + start_local.minute
    if start_local.second != 0 or start_min + mins > 1440:
        return None
    try:
        seq = max(0, int(props.get("SEQUENCE", "0")))
    except ValueError:
        seq = 0
    return {
        "summary": summary[:120],
        "location": _ics_unescape(props.get("LOCATION", "")).strip()[:120],
        "description": _ics_unescape(props.get("DESCRIPTION", "")).strip()[:400],
        "uid": props.get("UID", "")[:160],
        "sequence": seq,
        "day": start_local.strftime("%Y-%m-%d"),
        "start_min": start_min,
        "duration_min": mins,
        "timezone": str(zone),
        "start_utc": start_raw,
        "end_utc": end_raw,
    }


def comparison_cards(title: str, criteria: list[str], options: list[dict]) -> tuple[list[dict], dict]:
    """Validate and build standalone comparison + unit-aware chart cards for compare_options."""
    clean_title = (title or "").strip()[:80]
    clean_criteria = [str(c).strip()[:40] for c in (criteria or [])]
    if not clean_title or not (2 <= len(clean_criteria) <= 6) or not all(clean_criteria):
        raise ValueError("title 不能为空，且 criteria 需包含 2–6 个非空维度")
    if len(set(clean_criteria)) != len(clean_criteria):
        raise ValueError("criteria 维度名称不能重复")
    if not (2 <= len(options or []) <= 6):
        raise ValueError("options 需包含 2–6 个可选项")
    clean_options = []
    seen_names: set[str] = set()
    for opt in options:
        if not isinstance(opt, dict):
            raise ValueError("每个 option 需为对象 {name, values}")
        name = str(opt.get("name") or "").strip()[:60]
        vals = opt.get("values")
        if not name or name in seen_names or not isinstance(vals, list) or len(vals) != len(clean_criteria):
            raise ValueError("每个选项需有唯一名称且 values 数量与 criteria 一致")
        clean_vals = [str(v).strip()[:100] for v in vals]
        if not all(clean_vals):
            raise ValueError("选项的每个维度值不能为空")
        seen_names.add(name)
        clean_options.append({"name": name, "values": clean_vals})

    ref_id = "cmp_" + secrets.token_hex(6)
    columns = ["选项", *clean_criteria]
    rows = [[o["name"], *o["values"]] for o in clean_options]
    units = [""] + [m[1] if (m := re.search(r"[(（]([^()（）]+)[)）]$", col)) else "" for col in clean_criteria]
    series = []
    for i in range(1, len(columns)):
        parsed = [_UNIT_NUM.match(row[i]) for row in rows]
        if any(p is None for p in parsed):
            continue
        prefixes = {p.group(1) or "" for p in parsed}
        suffixes = {p.group(3) or "" for p in parsed}
        if len(prefixes) != 1 or len(suffixes) != 1:
            continue
        unit = (next(iter(suffixes)) or next(iter(prefixes)) or units[i]).strip()
        vals = [float(p.group(2).replace(",", "")) for p in parsed]
        if not all(math.isfinite(v) and abs(v) <= 2**53 - 1 for v in vals):
            continue
        if unit:
            units[i] = unit
        series.append({"column": i, "values": vals, "unit": unit})

    cards = [
        {
            "schema_version": 1,
            "kind": "comparison",
            "source_refs": [ref_id],
            "data": {
                "title": clean_title,
                "columns": columns,
                "rows": rows,
                "units": units,
                "standalone": True,
            },
        }
    ]
    if series:
        chart_data = {
            "column": series[0]["column"],
            "values": series[0]["values"],
            "labels": [r[0] for r in rows],
            "series": series,
        }
        cards.append({"schema_version": 1, "kind": "chart", "source_refs": [ref_id], "data": chart_data})
    desktop_payload = {"title": clean_title, "criteria": clean_criteria, "options": clean_options}
    return cards, desktop_payload


def spreadsheet(raw):
    from openpyxl import load_workbook
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        parts = archive.infolist()
        if len(parts) > 128 or sum(p.file_size for p in parts) > 8 * 1024**2:
            raise ValueError("oversized workbook")
        for part in parts:
            if part.filename.lower().endswith((".xml",".rels")):
                content = archive.read(part).replace(b"\\x00", b"").upper()
                if b"<!DOCTYPE" in content or b"<!ENTITY" in content:
                    raise ValueError("unsupported XML")
    book = load_workbook(io.BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        for sheet in book.worksheets:
            if sheet.sheet_state != "visible":
                continue
            if (sheet.max_column or 0) > 8 or (sheet.max_row or 0) > 51:
                continue
            rows = []
            for row in islice(sheet.iter_rows(), 52):
                if len(row)>8 or any(c.data_type in ("f","e") for c in row):
                    rows = []
                    break
                def display(c):
                    if c.value is None:
                        return ""
                    if c.is_date and hasattr(c.value, "isoformat"):
                        return c.value.isoformat().removesuffix("T00:00:00")
                    if isinstance(c.value,(int,float)) and c.number_format.endswith("%"):
                        return f"{c.value:.10%}".rstrip("%").rstrip("0").rstrip(".")+"%"
                    return str(c.value)
                rows.append([display(c) for c in row])
            if 2 <= len(rows) <= 51 and len(rows[0]) >= 2 and all(rows[0]):
                return rows
        raise ValueError("no simple table")
    finally:
        book.close()


def cards_for(db, root, attachments):
    cards = []
    for ref in attachments[:6]:
        art = db.get_artifact(ref["id"])
        if not art:
            continue

        def card(kind, data):
            cards.append(dict(schema_version=1, kind=kind, source_refs=[art["id"]], data=data))

        card("file", {"version": art["version"], "name": art["name"]})
        lower_name = art["name"].lower()
        if lower_name.endswith(".ics") and 0 < art["size_bytes"] <= 65536:
            try:
                path = (root / art["rel_path"]).resolve()
                if path.is_relative_to(root.resolve()) and path.is_file():
                    raw = path.read_bytes()
                    if len(raw) == art["size_bytes"] and hashlib.sha256(raw).hexdigest() == art["sha256"]:
                        cal = calendar_card(raw)
                        if cal:
                            card("calendar", cal)
            except (OSError, ValueError, RuntimeError):
                pass
            continue
        xlsx = lower_name.endswith(".xlsx")
        limit = 2 * 1024**2 if xlsx else 65536
        if not lower_name.endswith((".csv",".xlsx")) or not 0 < art["size_bytes"] <= limit:
            continue
        try:
            path = (root / art["rel_path"]).resolve()
            if not path.is_relative_to(root.resolve()) or not path.is_file():
                continue
            with path.open("rb") as stream:
                raw = stream.read(limit + 1)
            if len(raw) != art["size_bytes"] or hashlib.sha256(raw).hexdigest() != art["sha256"]:
                continue
            if xlsx:
                try:
                    columns, *rows = spreadsheet(raw)
                except Exception:
                    # Malformed Office archives must never interrupt file delivery.
                    continue
            else:
                columns, *rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True))
            if not (2 <= len(columns) <= 8 and 1 <= len(rows) <= 50 and all(columns)
                    and len(set(columns)) == len(columns)
                    and all(len(row) == len(columns) and row[0] for row in rows)
                    and all(len(cell) <= 100 for row in [columns, *rows] for cell in row)):
                continue
            units = [m[1] if (m := re.search(r"[(（]([^()（）]+)[)）]$", col)) else "" for col in columns]
            series = []
            for i in range(1, len(columns)):
                cells = [row[i] for row in rows]
                if all(v.endswith("%") for v in cells):
                    units[i] = "%"
                    cells = [v[:-1] for v in cells]
                if not all(re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?", v) for v in cells):
                    continue
                values = list(map(float, cells))
                if all(math.isfinite(v) and abs(v) <= 2**53-1 for v in values):
                    series.append(dict(column=i,values=values))
            card("comparison", dict(columns=columns, rows=rows, units=units))
            if series:
                chart = dict(**series[0],labels=[row[0] for row in rows])
                if len(series)>1:
                    chart["series"] = series
                card("chart", chart)
        except (OSError, ValueError, csv.Error, RuntimeError):
            continue
    if cards:
        cards.insert(0, dict(schema_version=1, kind="result", data={"count":len(attachments)},
                             source_refs=[a["id"] for a in attachments]))
    return cards


def travel_card(tool, raw):
    import json
    sources = {"mcp__travel__search_hotels":"hotel", "mcp__travel__flight_link":"flight",
               "mcp__travel__map_link":"map", "mcp__12306__query_train_tickets":"rail",
               "mcp__weather__get_weather":"weather"}
    if tool not in sources:
        return None
    kind = sources[tool]
    try:
        data = json.loads(raw) if isinstance(raw,str) else raw
        if not isinstance(data,dict) or data.get("ok") is False:
            return None
        if kind == "hotel":
            rows = data["hotels"][:6]
            title = data["city"]+" "+data.get("area","")
            detail = f'{data["check_in"]} 至 {data["check_out"]} · {data["adults"]} 位成人 · 1 间'
            url = data["source"]
        elif kind == "rail":
            q = data["query"]
            title, detail = f'{q["from"]} → {q["to"]}', q["date"]
            rows = [dict(name=f'{r["车次"]} · {r["发车"]} → {r["到达"]}',
                         location=f'{r["出发站"]} → {r["到达站"]} · 二等座 {r["二等座"]}') for r in data["trains"][:6]]
            url = 'https://www.12306.cn/'
        elif kind == "weather":
            title,detail,url = data["city"],"当地天气 · Open-Meteo","https://open-meteo.com/"
            d = data["daily"]
            rows = [dict(name=day,location=f"{lo}–{hi} °C"+(f" · 降水概率 {rain}%" if rain is not None else ""))
                    for day,lo,hi,rain in list(zip(d["time"],d["temperature_2m_min"],d["temperature_2m_max"],
                                                  d["precipitation_probability_max"]))[:7]
                    if lo is not None and hi is not None]
        else:
            title,detail,url,rows = data["title"],data["detail"],data["url"],[]
        return dict(kind="travel",schema_version=1,source_refs=[tool],
                    data=dict(category=kind,title=title,detail=detail,url=url,rows=rows,checked=data.get("checked")))
    except (KeyError,TypeError,ValueError,IndexError):
        return None

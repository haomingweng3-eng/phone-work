"""SSRF-safe read-only webpage watcher: digest, keyword, and numeric threshold modes."""
from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import math
import re
import socket
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

_TAGS = re.compile(r"<script.*?</script>|<style.*?</style>|<noscript.*?</noscript>|<[^>]+>", re.S | re.I)
_CGNAT = ipaddress.ip_network("100.64.0.0/10")
_MAX_BYTES = 512 * 1024
_HEADERS = {
    "User-Agent": "PhoneWork-Watcher/1.0 (+https://phonework.local)",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


def _is_public_ip(raw: str) -> bool:
    try:
        ip = ipaddress.ip_address(raw)
    except ValueError:
        return False
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
        return False
    if isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT:
        return False
    return True


def _validate_public_url(url: str) -> str:
    clean = (url or "").strip()
    parts = urlsplit(clean)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise ValueError("仅支持公开 http(s) 网页地址")
    host = parts.hostname.strip().lower()
    if host in ("localhost", "localhost.localdomain") or host.endswith((".local", ".internal", ".ts.net")):
        raise ValueError("禁止监控本机或私网地址")
    try:
        infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"无法解析目标域名: {host}") from exc
    addrs = {item[4][0] for item in infos if item[4]}
    if not addrs or not all(_is_public_ip(addr) for addr in addrs):
        raise ValueError("目标地址解析到非公网 IP，已拒绝访问")
    return clean


def _fetch_public_sync(url: str) -> tuple[str, bytes, str]:
    target = _validate_public_url(url)
    with httpx.Client(headers=_HEADERS, timeout=15.0, follow_redirects=False, trust_env=False) as client:
        for _ in range(4):
            with client.stream("GET", target) as resp:
                if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
                    next_url = str(resp.url.join(resp.headers["location"]))
                    target = _validate_public_url(next_url)
                    continue
                resp.raise_for_status()
                buf = bytearray()
                for chunk in resp.iter_bytes():
                    buf.extend(chunk)
                    if len(buf) > _MAX_BYTES:
                        raise ValueError("网页超过 512 KB，无法完整比对")
                charset = resp.charset_encoding or "utf-8"
                return str(resp.url), bytes(buf), charset
    raise ValueError("网页重定向次数过多")


def _extract_text(html: str) -> str:
    return " ".join(_TAGS.sub(" ", html).split())


async def check_watch(
    data_dir: Path,
    scope_id: str,
    *,
    url: str,
    mode: str = "digest",
    keyword: str = "",
    number: float | None = None,
    above: bool = True,
    number_pattern: str = "",
    limit: int = 400,
    fetcher=None,
) -> dict[str, Any]:
    """Compare a public webpage against its stored snapshot and report only meaningful changes."""
    clean_url = (url or "").strip()
    mode = (mode or "digest").strip().lower()
    term = (keyword or "").strip()
    pattern = (number_pattern or "").strip() or r"-?\d+(?:\.\d+)?"
    limit = max(80, min(2000, int(limit or 400)))

    if mode not in ("digest", "keyword", "numeric"):
        raise ValueError("mode 必须为 digest、keyword 或 numeric")
    if mode == "keyword" and not term:
        raise ValueError("keyword 模式必须提供关键词")
    if mode == "numeric" and (not isinstance(number, (int, float)) or not math.isfinite(number)):
        raise ValueError("numeric 模式必须提供有效数值阈值")
    if mode == "numeric":
        try:
            compiled = re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"number_pattern 正则无效: {exc}") from exc
    else:
        compiled = None

    fetch_fn = fetcher or _fetch_public_sync
    final_url, raw, charset = await asyncio.to_thread(fetch_fn, clean_url)
    if len(raw) > _MAX_BYTES:
        raise ValueError("网页超过 512 KB，无法完整比对")
    text = _extract_text(raw.decode(charset, errors="replace"))
    if not text:
        raise ValueError("网页没有可读正文，保留上次记录")

    snap_dir = data_dir / "watch"
    snap_dir.mkdir(parents=True, exist_ok=True)
    identity = [scope_id, clean_url, mode, term, number, bool(above), pattern]
    key = hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode("utf-8")).hexdigest()
    snap_path = snap_dir / f"{key}.json"
    previous = json.loads(snap_path.read_text("utf-8")) if snap_path.is_file() else None
    old_text = previous.get("text", "") if isinstance(previous, dict) else ""

    value: float | None = None
    hit = False
    if mode == "numeric" and compiled is not None:
        m = compiled.search(text)
        if not m:
            raise ValueError("页面中未匹配到监控数值，保留上次记录")
        raw_num = (m.group(1) if m.groups() else m.group(0)).replace(",", "")
        value = float(raw_num)
        if not math.isfinite(value):
            raise ValueError("匹配到的监控数值无效")
        hit = value > float(number) if above else value < float(number)
    elif mode == "keyword":
        hit = term.casefold() in text.casefold()

    prev_hit = bool(previous.get("hit")) if isinstance(previous, dict) else False
    if previous is None:
        changed = False
        reason = "baseline"
    elif mode == "digest":
        changed = old_text != text
        reason = "digest_changed" if changed else "unchanged"
    else:
        changed = hit and not prev_hit
        reason = ("threshold_crossed" if mode == "numeric" else "keyword_seen") if changed else "unchanged"

    if previous is None or old_text != text or prev_hit != hit or previous.get("value") != value:
        tmp = snap_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"text": text, "value": value, "hit": hit, "url": final_url}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(snap_path)

    diff_idx = next((i for i, (a, b) in enumerate(zip(old_text, text)) if a != b), min(len(old_text), len(text)))
    if mode == "keyword" and hit:
        found = text.casefold().find(term.casefold())
        if found >= 0:
            diff_idx = found
    elif mode == "numeric" and compiled is not None:
        m = compiled.search(text)
        if m:
            diff_idx = m.start()
    start = max(0, diff_idx - min(60, limit // 3))
    return {
        "ok": True,
        "url": final_url,
        "mode": mode,
        "changed": changed,
        "reason": reason,
        "value": value,
        "previous_value": previous.get("value") if isinstance(previous, dict) else None,
        "excerpt": text[start : start + limit],
    }

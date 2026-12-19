"""Windows local PC file bridge daemon for Phone Work x Zivora.

Exposes ONLY user-authorized Desktop and Documents folders over an outbound
Tailscale WSS connection to the personal ECS workstation so the user can fetch
local PC files from their phone anywhere.
"""
from __future__ import annotations

import argparse
import asyncio
import ctypes
from ctypes import wintypes
import datetime as dt
import json
import logging
import os
from pathlib import Path
import platform
import re
import socket
import sys
import time
from typing import Any

import httpx
import websockets

APP_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PhoneWork" / "PcBridge"
CONFIG_PATH = APP_DIR / "config.json"
LOG_PATH = APP_DIR / "bridge.log"
STATION_FALLBACK = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PhoneWork" / "Windows" / "station.txt"

MAX_SCAN_DEPTH = 4
MAX_SCAN_FILES_PER_ROOT = 12000
DEFAULT_MAX_BYTES = 35 * 1024 * 1024

SKIP_DIRS = frozenset({
    ".git", ".svn", ".hg", "node_modules", "__pycache__", ".venv", "venv",
    "$recycle.bin", "system volume information", ".idea", ".vscode",
})
SKIP_NAMES = frozenset({"desktop.ini", "thumbs.db", ".ds_store"})
SKIP_EXTS = frozenset({".lnk", ".tmp", ".crdownload", ".part"})


def _known_windows_folder(csidl: int, fallback: Path) -> Path:
    if platform.system() == "Windows":
        try:
            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            # SHGetFolderPathW(0, csidl, 0, SHGFP_TYPE_CURRENT=0, buf)
            res = ctypes.windll.shell32.SHGetFolderPathW(0, csidl, 0, 0, buf)
            if res == 0 and buf.value:
                p = Path(buf.value)
                if p.exists():
                    return p.resolve()
        except Exception:
            pass
    return fallback.resolve()


def get_authorized_roots() -> dict[str, Path]:
    """Strictly authorize ONLY the user's Desktop and Documents directories."""
    desktop = _known_windows_folder(0x0010, Path.home() / "Desktop")
    documents = _known_windows_folder(0x0005, Path.home() / "Documents")
    roots: dict[str, Path] = {}
    if desktop.is_dir():
        roots["desktop"] = desktop
    if documents.is_dir():
        roots["documents"] = documents
    return roots


def _safe_resolve(roots: dict[str, Path], root_key: str, rel_path: str) -> Path:
    base = roots.get(root_key)
    if base is None:
        raise ValueError(f"未授权目录：{root_key}")
    raw = str(rel_path or "").strip().replace("\\", "/")
    if not raw or raw.startswith("/") or ":" in raw or "\x00" in raw:
        raise ValueError("文件路径非法")
    parts = [p for p in raw.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise ValueError("不允许访问授权目录之外的路径")
    base_res = base.resolve()
    target = (base_res / Path(*parts)).resolve()
    if target != base_res and base_res not in target.parents:
        raise ValueError("路径越界，已拒绝访问")
    if not target.is_file():
        raise FileNotFoundError(f"文件不存在：{rel_path}")
    return target


def _score_match(name: str, rel: str, query: str) -> int:
    if not query:
        return 10
    q = query.lower().strip()
    nl = name.lower()
    rl = rel.lower()
    if nl == q or Path(nl).stem == q:
        return 100
    if q in nl:
        return 80
    if q in rl:
        return 60
    tokens = [t for t in re.split(r"[\s_\-./\\]+", q) if t]
    if tokens and all(t in rl for t in tokens):
        return 50 + min(20, len(tokens) * 5)
    # Character-level fallback for Chinese/mixed fuzzy phrases
    hits = sum(1 for t in tokens if t in rl)
    if hits > 0 and len(tokens) > 1:
        return 20 + hits * 10
    return 0


def search_local_files(
    roots: dict[str, Path],
    query: str = "",
    folder: str = "",
    ext: str = "",
    limit: int = 12,
) -> dict[str, Any]:
    wanted_roots = (
        {folder: roots[folder]}
        if folder in roots
        else dict(roots)
    )
    want_ext = ("." + ext.lower().lstrip(".")) if ext.strip() else ""
    candidates: list[tuple[int, float, dict[str, Any]]] = []

    for root_key, root_path in wanted_roots.items():
        scanned = 0
        root_res = root_path.resolve()
        for dirpath, dirnames, filenames in os.walk(root_res):
            cur = Path(dirpath)
            try:
                rel_dir = cur.relative_to(root_res)
                depth = len(rel_dir.parts)
            except ValueError:
                dirnames[:] = []
                continue
            if depth >= MAX_SCAN_DEPTH:
                dirnames[:] = []
            else:
                dirnames[:] = [
                    d for d in dirnames
                    if d.lower() not in SKIP_DIRS and not d.startswith(".")
                ]

            for fname in filenames:
                scanned += 1
                if scanned > MAX_SCAN_FILES_PER_ROOT:
                    break
                fl = fname.lower()
                if fl in SKIP_NAMES or fl.startswith("~$") or fl.startswith("."):
                    continue
                suffix = Path(fl).suffix
                if suffix in SKIP_EXTS:
                    continue
                if want_ext and suffix != want_ext:
                    continue
                full = cur / fname
                try:
                    rel_posix = full.relative_to(root_res).as_posix()
                except ValueError:
                    continue
                score = _score_match(fname, rel_posix, query)
                if score <= 0:
                    continue
                try:
                    st = full.stat()
                except OSError:
                    continue
                if st.st_size <= 0:
                    continue
                mtime_str = dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
                candidates.append((
                    score,
                    st.st_mtime,
                    {
                        "root": root_key,
                        "folder_label": "桌面" if root_key == "desktop" else "文档",
                        "rel_path": rel_posix,
                        "name": fname,
                        "size_bytes": st.st_size,
                        "modified_at": mtime_str,
                    },
                ))
            if scanned > MAX_SCAN_FILES_PER_ROOT:
                break

    candidates.sort(key=lambda item: (-item[0], -item[1]))
    top = [row for _, _, row in candidates[: max(1, min(20, limit))]]
    return {
        "ok": True,
        "query": query,
        "count": len(top),
        "total_matched": len(candidates),
        "files": top,
    }


async def push_local_file(
    station: str,
    token: str,
    roots: dict[str, Path],
    transfer_id: str,
    root_key: str,
    rel_path: str,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> dict[str, Any]:
    try:
        target = _safe_resolve(roots, root_key, rel_path)
        size = target.stat().st_size
        if size <= 0:
            return {"ok": False, "error": f"文件为空：{target.name}"}
        if size > max_bytes:
            mb = round(size / (1024 * 1024), 1)
            lim = round(max_bytes / (1024 * 1024), 1)
            return {"ok": False, "error": f"文件「{target.name}」大小为 {mb}MB，超过单次传输上限 {lim}MB"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    url = f"{station.rstrip('/')}/api/pc-bridge/push/{transfer_id}"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        async with httpx.AsyncClient(timeout=85.0, trust_env=False) as client:
            with target.open("rb") as fh:
                resp = await client.post(
                    url,
                    headers=headers,
                    files={"file": (target.name, fh, "application/octet-stream")},
                )
        if resp.status_code != 200:
            detail = ""
            try:
                detail = resp.json().get("detail", "")
            except Exception:
                detail = resp.text[:160]
            return {"ok": False, "error": f"上传到云端失败（HTTP {resp.status_code}）：{detail}"}
        return {"ok": True, "name": target.name, "size_bytes": size}
    except Exception as exc:
        return {"ok": False, "error": f"上传文件到云端出错：{exc}"}


def load_config() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"未找到配置文件：{CONFIG_PATH}")
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if not cfg.get("station") and STATION_FALLBACK.exists():
        cfg["station"] = STATION_FALLBACK.read_text(encoding="utf-8").strip().rstrip("/")
    if not cfg.get("station") or not cfg.get("token"):
        raise ValueError("配置缺少 station 或 token")
    cfg.setdefault("pc_id", f"win-{socket.gethostname().lower()}")
    cfg.setdefault("pc_name", socket.gethostname() or "Windows PC")
    return cfg


async def run_bridge(cfg: dict[str, Any], log: logging.Logger) -> None:
    station = str(cfg["station"]).rstrip("/")
    token = str(cfg["token"])
    ws_base = station.replace("https://", "wss://", 1).replace("http://", "ws://", 1)
    ws_url = f"{ws_base}/api/pc-bridge"
    backoff = 2.0

    while True:
        roots = get_authorized_roots()
        log.info("Connecting PC Bridge to %s (roots=%s)", ws_url, {k: str(v) for k, v in roots.items()})
        try:
            async with websockets.connect(
                ws_url,
                additional_headers={"Authorization": f"Bearer {token}"},
                proxy=None,
                open_timeout=15,
                ping_interval=25,
                ping_timeout=20,
                max_size=2 * 1024 * 1024,
            ) as ws:
                await ws.send(json.dumps({
                    "type": "hello",
                    "platform": "windows",
                    "pc_id": cfg["pc_id"],
                    "pc_name": cfg["pc_name"],
                    "roots": list(roots.keys()),
                }, ensure_ascii=False))
                ack_raw = await asyncio.wait_for(ws.recv(), timeout=10)
                ack = json.loads(ack_raw)
                if not ack.get("ok"):
                    raise RuntimeError(f"Handshake rejected: {ack}")
                log.info("PC Bridge connected & ready (pc_name=%s, roots=%s)", cfg["pc_name"], list(roots.keys()))
                backoff = 2.0

                async for raw in ws:
                    try:
                        msg = json.loads(raw)
                    except Exception:
                        continue
                    mtype = msg.get("type")
                    cmd_id = str(msg.get("command_id", ""))
                    if mtype == "pc_search_files":
                        live_roots = get_authorized_roots()
                        res = await asyncio.to_thread(
                            search_local_files,
                            live_roots,
                            str(msg.get("query", "")),
                            str(msg.get("folder", "")),
                            str(msg.get("ext", "")),
                            int(msg.get("limit", 12) or 12),
                        )
                        log.info("Search query=%r folder=%r -> %d matches", msg.get("query"), msg.get("folder"), res.get("count", 0))
                        await ws.send(json.dumps({
                            "type": "pc_search_result",
                            "command_id": cmd_id,
                            "result": res,
                        }, ensure_ascii=False))
                    elif mtype == "pc_fetch_file":
                        live_roots = get_authorized_roots()
                        transfer_id = str(msg.get("transfer_id", ""))
                        root_key = str(msg.get("root", ""))
                        rel_path = str(msg.get("rel_path", ""))
                        max_bytes = int(msg.get("max_bytes", DEFAULT_MAX_BYTES) or DEFAULT_MAX_BYTES)
                        log.info("Fetching %s/%s (transfer=%s)", root_key, rel_path, transfer_id[:8])
                        res = await push_local_file(station, token, live_roots, transfer_id, root_key, rel_path, max_bytes)
                        log.info("Fetch result ok=%s name=%s err=%s", res.get("ok"), res.get("name"), res.get("error"))
                        await ws.send(json.dumps({
                            "type": "pc_fetch_result",
                            "command_id": cmd_id,
                            "result": res,
                        }, ensure_ascii=False))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("PC Bridge disconnected (%s); reconnecting in %.0fs", exc, backoff)
            await asyncio.sleep(backoff)
            backoff = min(20.0, backoff * 1.6)


def main() -> None:
    parser = argparse.ArgumentParser(description="Phone Work Windows PC Local File Bridge")
    parser.add_argument("--check-roots", action="store_true", help="Print authorized Desktop/Documents folders and exit")
    args = parser.parse_args()

    if args.check_roots:
        roots = get_authorized_roots()
        print(json.dumps({k: str(v) for k, v in roots.items()}, ensure_ascii=False, indent=2))
        return

    APP_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(LOG_PATH, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    log = logging.getLogger("pc_bridge")
    cfg = load_config()
    try:
        asyncio.run(run_bridge(cfg, log))
    except KeyboardInterrupt:
        log.info("PC Bridge stopped")


if __name__ == "__main__":
    main()

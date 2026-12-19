"""Reverse WebSocket bridge for fetching user-authorized local PC files (Desktop & Documents)."""
from __future__ import annotations

import asyncio
import contextlib
import re
import secrets
import time
from pathlib import Path
from typing import Any

from .db import short_id

ALLOWED_ROOTS = frozenset({"desktop", "documents"})
MAX_TRANSFER_BYTES = 35 * 1024 * 1024  # 35 MB safety cap


def sanitize_rel_path(rel_path: str) -> str:
    raw = str(rel_path or "").strip().replace("\\", "/")
    if not raw or raw.startswith("/") or ":" in raw or "\x00" in raw:
        raise ValueError("文件路径非法")
    parts = [p for p in raw.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise ValueError("不允许越权路径")
    return "/".join(parts)


def safe_dest_filename(name: str) -> str:
    base = Path(str(name or "").replace("\\", "/")).name.strip()
    base = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base)
    if not base or base in (".", ".."):
        base = f"pc_file_{short_id('f')}"
    return base[:180]


class PcBridgeHub:
    """Holds live Windows PC file-bridge WebSocket connections for remote local file retrieval."""

    def __init__(self, workspace_dir: Path) -> None:
        self.workspace_dir = workspace_dir
        self._sockets: dict[Any, dict[str, Any]] = {}
        self._pending: dict[str, tuple[Any, asyncio.Future]] = {}
        self._transfers: dict[str, dict[str, Any]] = {}

    @property
    def connected_count(self) -> int:
        return len(self._sockets)

    def status(self) -> dict[str, Any]:
        return {
            "connected": len(self._sockets) > 0,
            "count": len(self._sockets),
            "pcs": [
                {
                    "pc_id": info.get("pc_id", ""),
                    "pc_name": info.get("pc_name", "Windows PC"),
                    "roots": info.get("roots", ["desktop", "documents"]),
                    "connected_at": info.get("connected_at", 0),
                }
                for info in self._sockets.values()
            ],
        }

    def register(self, ws: Any, hello: dict[str, Any]) -> None:
        pc_id = str(hello.get("pc_id") or hello.get("binding") or "default-pc")[:128]
        for old, info in list(self._sockets.items()):
            if old != ws and info.get("pc_id") == pc_id:
                self.unregister(old)
        roots = [r for r in (hello.get("roots") or ["desktop", "documents"]) if r in ALLOWED_ROOTS]
        self._sockets[ws] = {
            "pc_id": pc_id,
            "pc_name": str(hello.get("pc_name") or "个人电脑")[:80],
            "binding": str(hello.get("binding") or ""),
            "roots": roots or ["desktop", "documents"],
            "connected_at": time.time(),
        }

    def unregister(self, ws: Any) -> None:
        info = self._sockets.pop(ws, None)
        for cmd_id, (owner, fut) in list(self._pending.items()):
            if owner == ws and not fut.done():
                fut.set_result({"ok": False, "error": "个人电脑文件桥连接已断开，请确认电脑在线后重试。"})
        if info:
            binding = info.get("binding", "")
            for tid, tr in list(self._transfers.items()):
                if tr.get("binding") == binding and not tr["future"].done():
                    tr["future"].set_result({"ok": False, "error": "电脑在传输文件时断开连接，请重试。"})
                    self._transfers.pop(tid, None)

    def resolve_response(self, ws: Any, command_id: str, result: Any) -> None:
        item = self._pending.get(command_id)
        if not item:
            return
        owner, fut = item
        if owner != ws or fut.done():
            return
        fut.set_result(result if isinstance(result, dict) else {"ok": False, "error": "电脑返回格式无效"})

    def _pick_socket(self) -> tuple[Any, dict[str, Any]] | tuple[None, None]:
        if not self._sockets:
            return None, None
        # Pick the most recently connected PC bridge socket
        ws, info = max(self._sockets.items(), key=lambda kv: kv[1].get("connected_at", 0))
        return ws, info

    def _prune_transfers(self) -> None:
        now = time.monotonic()
        for tid, tr in list(self._transfers.items()):
            if tr.get("expires_at", 0) < now:
                if not tr["future"].done():
                    tr["future"].set_result({"ok": False, "error": "文件传输超时"})
                self._transfers.pop(tid, None)

    async def search_files(
        self,
        query: str = "",
        folder: str = "",
        ext: str = "",
        limit: int = 12,
        timeout: float = 20.0,
    ) -> dict[str, Any]:
        ws, info = self._pick_socket()
        if ws is None or info is None:
            return {
                "ok": False,
                "code": "pc_offline",
                "error": "个人电脑文件桥当前未在线，请确认家里/宿舍的 Windows 电脑已开机并运行 PC 文件桥。",
            }
        norm_folder = str(folder or "").strip().lower()
        if norm_folder in ("桌面", "desktop"):
            norm_folder = "desktop"
        elif norm_folder in ("文档", "我的文档", "documents", "doc"):
            norm_folder = "documents"
        elif norm_folder and norm_folder not in ALLOWED_ROOTS:
            return {"ok": False, "error": "仅支持检索已授权的「桌面(desktop)」和「文档(documents)」目录。"}

        cmd_id = short_id("pcq")
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._pending[cmd_id] = (ws, fut)
        try:
            await asyncio.wait_for(
                ws.send_json({
                    "type": "pc_search_files",
                    "command_id": cmd_id,
                    "query": str(query or "").strip()[:120],
                    "folder": norm_folder,
                    "ext": str(ext or "").strip().lower().lstrip(".")[:16],
                    "limit": max(1, min(20, int(limit or 12))),
                }),
                5.0,
            )
            res = await asyncio.wait_for(fut, timeout=timeout)
        except (TimeoutError, OSError, RuntimeError):
            res = {"ok": False, "error": "查询电脑文件超时，请检查电脑网络连接。"}
        finally:
            self._pending.pop(cmd_id, None)

        if isinstance(res, dict) and res.get("ok"):
            res.setdefault("pc_name", info.get("pc_name", "个人电脑"))
            res.setdefault("authorized_roots", ["桌面 (desktop)", "文档 (documents)"])
        return res

    async def fetch_file(
        self,
        root: str,
        rel_path: str,
        dest_dir: Path,
        timeout: float = 90.0,
    ) -> dict[str, Any]:
        ws, info = self._pick_socket()
        if ws is None or info is None:
            return {
                "ok": False,
                "code": "pc_offline",
                "error": "个人电脑文件桥当前未在线，请确认 Windows 电脑已开机并运行 PC 文件桥。",
            }
        norm_root = str(root or "").strip().lower()
        if norm_root in ("桌面", "desktop"):
            norm_root = "desktop"
        elif norm_root in ("文档", "我的文档", "documents"):
            norm_root = "documents"
        if norm_root not in ALLOWED_ROOTS:
            return {"ok": False, "error": "仅允许从已授权的「桌面(desktop)」或「文档(documents)」目录读取文件。"}
        try:
            clean_rel = sanitize_rel_path(rel_path)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}

        self._prune_transfers()
        dest_dir.mkdir(parents=True, exist_ok=True)
        transfer_id = secrets.token_urlsafe(24)
        cmd_id = short_id("pcf")
        loop = asyncio.get_running_loop()
        transfer_fut: asyncio.Future = loop.create_future()
        cmd_fut: asyncio.Future = loop.create_future()
        self._transfers[transfer_id] = {
            "binding": info.get("binding", ""),
            "dest_dir": dest_dir,
            "expected_name": safe_dest_filename(clean_rel),
            "future": transfer_fut,
            "expires_at": time.monotonic() + timeout + 15.0,
        }
        self._pending[cmd_id] = (ws, cmd_fut)
        try:
            await asyncio.wait_for(
                ws.send_json({
                    "type": "pc_fetch_file",
                    "command_id": cmd_id,
                    "transfer_id": transfer_id,
                    "root": norm_root,
                    "rel_path": clean_rel,
                    "max_bytes": MAX_TRANSFER_BYTES,
                }),
                5.0,
            )
            # Wait for either upload completion OR early PC error response
            done, _ = await asyncio.wait(
                {transfer_fut, cmd_fut},
                timeout=timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if transfer_fut in done:
                return transfer_fut.result()
            if cmd_fut in done:
                cmd_res = cmd_fut.result()
                if not cmd_res.get("ok", False):
                    return cmd_res
                # PC confirmed upload started/finished; await transfer_fut briefly
                return await asyncio.wait_for(transfer_fut, timeout=30.0)
            return {"ok": False, "error": "从电脑传输文件超时，请检查文件大小或电脑网络连接。"}
        except (TimeoutError, OSError, RuntimeError):
            return {"ok": False, "error": "从电脑传输文件失败或超时。"}
        finally:
            self._pending.pop(cmd_id, None)
            self._transfers.pop(transfer_id, None)

    def validate_transfer(self, transfer_id: str, caller_binding: str) -> dict[str, Any] | None:
        self._prune_transfers()
        tr = self._transfers.get(transfer_id)
        if not tr:
            return None
        if tr.get("binding") and caller_binding != tr.get("binding"):
            return None
        return tr

    def complete_transfer(self, transfer_id: str, saved_path: Path, size_bytes: int) -> None:
        tr = self._transfers.pop(transfer_id, None)
        if tr and not tr["future"].done():
            tr["future"].set_result({
                "ok": True,
                "saved_path": saved_path,
                "name": saved_path.name,
                "size_bytes": size_bytes,
            })

    def fail_transfer(self, transfer_id: str, error: str) -> None:
        tr = self._transfers.pop(transfer_id, None)
        if tr and not tr["future"].done():
            tr["future"].set_result({"ok": False, "error": error})

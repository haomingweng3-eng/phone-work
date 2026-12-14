"""DeepSeek Harness (`@deepseek-ai/dsh`) Flagship Kernel Bridge with Zero-Risk Fallback.

Allows Grok Bot's Cloud Computer to delegate complex long-horizon tasks to DeepSeek Harness
(`@deepseek-ai/dsh` headless profile + Cordis overlay patch) while:
1. Keeping all state isolated inside `cloud-backend/data/dsh_home` (never touches global `~/.dsh`).
2. Automatically syncing active LLM model/base_url/api_key, enabled MCP servers from `McpHub`,
   and our `grokbot-bridge` MCP server into `grokbot-overlay.patch.yml`.
3. Automatically discovering newly generated files in `workspace/` and delivering them back into
   the mobile chat bubble as real downloadable artifacts.
4. Gracefully falling back to our built-in `native_mcp` (+ `browser-use`) engine whenever DSH is
   not installed or encounters an error, guaranteeing 100% uptime.
"""
from __future__ import annotations

import asyncio
import json
import os
import platform
import re
import signal
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

from .config import CloudSettings
from .mcp_hub import McpHub
from .planner import CloudModelPlanner, _runtime_clock_block, is_domestic


def _yaml_str(val: str) -> str:
    return json.dumps(str(val), ensure_ascii=False)


class DshBridge:
    """Manages local `@deepseek-ai/dsh` installation, Cordis MCP patch generation, and runs."""

    def __init__(self, settings: CloudSettings, planner: CloudModelPlanner, mcp_hub: McpHub) -> None:
        self.settings = settings
        self.planner = planner
        self.mcp_hub = mcp_hub
        self.dsh_home = settings.data_dir / "dsh_home"
        self.dsh_runtime_dir = Path(__file__).resolve().parents[1] / "dsh-runtime"
        self.dsh_home.mkdir(parents=True, exist_ok=True)

    def _find_dsh_command(self) -> tuple[str, list[str], str]:
        """Returns (executable, base_args, source_label) for `@deepseek-ai/dsh`."""
        # 1. Pre-installed local runtime under cloud-backend/dsh-runtime
        local_bin = self.dsh_runtime_dir / "node_modules" / ".bin"
        for name in ("dsh.cmd", "dsh"):
            cand = local_bin / name
            if cand.is_file():
                return str(cand), [], "local"
        # 2. Repo-level node_modules fallback
        repo_bin = Path(__file__).resolve().parents[2] / "node_modules" / ".bin"
        for name in ("dsh.cmd", "dsh"):
            cand = repo_bin / name
            if cand.is_file():
                return str(cand), [], "workspace"
        # 3. Globally installed `dsh` binary on PATH
        global_dsh = shutil.which("dsh.cmd") or shutil.which("dsh")
        if global_dsh:
            return global_dsh, [], "global"
        return "", [], "not_installed"

    def status(self) -> dict[str, Any]:
        exe, _, source = self._find_dsh_command()
        node_exe = shutil.which("node") or ""
        npx_exe = shutil.which("npx.cmd") or shutil.which("npx") or ""
        return {
            "installed": bool(exe),
            "source": source,
            "executable": exe,
            "node_available": bool(node_exe),
            "npx_available": bool(npx_exe),
            "dsh_home": str(self.dsh_home),
            "package": "@deepseek-ai/dsh",
        }

    async def install_local(self, timeout_sec: float = 240.0) -> dict[str, Any]:
        """Installs `@deepseek-ai/dsh` into isolated `cloud-backend/dsh-runtime/`."""
        npm_exe = shutil.which("npm.cmd") or shutil.which("npm")
        if not npm_exe:
            return {"ok": False, "error": "未检测到 npm（请先安装 Node.js v20+）"}
        self.dsh_runtime_dir.mkdir(parents=True, exist_ok=True)
        pkg_json = self.dsh_runtime_dir / "package.json"
        if not pkg_json.is_file():
            pkg_json.write_text('{"name":"grokbot-dsh-runtime","private":true}\n', encoding="utf-8")
        t0 = time.perf_counter()
        clean_env = {**os.environ, "NO_PROXY": "*"}
        for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            clean_env.pop(k, None)
        last_err = ""
        for registry in ("https://registry.npmmirror.com", "https://registry.npmjs.org"):
            try:
                proc = await asyncio.create_subprocess_exec(
                    npm_exe,
                    "install",
                    "--no-audit",
                    "--no-fund",
                    f"--registry={registry}",
                    "@deepseek-ai/dsh",
                    cwd=str(self.dsh_runtime_dir),
                    env=clean_env,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
                ok = proc.returncode == 0 and self.status()["installed"]
                if ok:
                    return {
                        "ok": True,
                        "elapsed_sec": round(time.perf_counter() - t0, 1),
                        "status": self.status(),
                        "error": "",
                    }
                last_err = err_b.decode("utf-8", errors="replace")[-400:] or out_b.decode("utf-8", errors="replace")[-400:]
            except asyncio.TimeoutError:
                last_err = f"安装 @deepseek-ai/dsh 超时（>{int(timeout_sec)}s）"
            except Exception as exc:
                last_err = str(exc)
        return {"ok": False, "elapsed_sec": round(time.perf_counter() - t0, 1), "status": self.status(), "error": last_err}

    def write_overlay_patch(self, bot_name: str, bot_persona: str) -> Path:
        """Generates a fresh Cordis overlay YAML mounting all enabled MCP servers + grokbot-bridge."""
        patch_path = self.dsh_home / "grokbot-overlay.patch.yml"
        insert_blocks: list[str] = []

        # 1. Mount our internal grokbot-bridge MCP server
        backend_root = str(Path(__file__).resolve().parents[1])
        insert_blocks.append(
            "\n".join([
                "    - id: mcp-grokbot-bridge",
                "      name: '@deepseek-ai/dsh-mcp-client'",
                "      config:",
                "        serverName: grokbot",
                "        transport: stdio",
                f"        command: {_yaml_str(sys.executable)}",
                "        args:",
                "          - '-m'",
                "          - 'app.mcp_grokbot_bridge_server'",
                "        env:",
                f"          PYTHONPATH: {_yaml_str(backend_root)}",
                f"          GROKBOT_GATEWAY_URL: {_yaml_str(f'http://127.0.0.1:{self.settings.port}')}",
            ])
        )

        # 2. Mirror all user-enabled MCP servers from McpHub
        for srv in self.mcp_hub.list_servers():
            if not srv.get("enabled"):
                continue
            sid = str(srv["id"])
            # Never write private environment values to a patch, or bypass calendar approvals.
            if sid == "calendar" or srv.get("headers") or srv.get("env"):
                continue
            if srv.get("transport") == "streamable-http" and srv.get("url"):
                insert_blocks.append(
                    "\n".join([
                        f"    - id: mcp-{sid}",
                        "      name: '@deepseek-ai/dsh-mcp-client'",
                        "      config:",
                        f"        serverName: {_yaml_str(sid)}",
                        "        transport: streamable-http",
                        f"        url: {_yaml_str(srv['url'])}",
                    ])
                )
            elif srv.get("command"):
                lines = [
                    f"    - id: mcp-{sid}",
                    "      name: '@deepseek-ai/dsh-mcp-client'",
                    "      config:",
                    f"        serverName: {_yaml_str(sid)}",
                    "        transport: stdio",
                    f"        command: {_yaml_str(srv['command'])}",
                    "        args:",
                ]
                for a in srv.get("args") or []:
                    lines.append(f"          - {_yaml_str(str(a))}")
                insert_blocks.append("\n".join(lines))

        cfg = self.planner.current_config()
        model_id = cfg.get("model") or self.settings.default_model
        base_url = (cfg.get("base_url") or self.settings.default_base_url).rstrip("/")
        if base_url.endswith("/chat/completions"):
            base_url = base_url[: -len("/chat/completions")]

        clock_hint = _runtime_clock_block(self.settings.timezone)
        persona = (
            f"你是运行在 Grok Bot 云电脑上的专业助手「{bot_name}」（{bot_persona}）。\n"
            f"{clock_hint}\n"
            "请用自然简洁的中文直接动手办事并汇报成果；优先使用已挂载的 MCP 联网/数据工具；"
            "输出文件（Excel/图表/文档）请保存在当前工作区的 artifacts/ 目录下。"
        )
        yaml_doc = (
            "# Auto-generated by Grok Bot V4 DSH Bridge\n"
            "- id: llm-pi-ai\n"
            "  name: '@deepseek-ai/dsh-llm-pi-ai'\n"
            "  config:\n"
            "    providers:\n"
            "      grokbot-llm:\n"
            "        displayName: GrokBot LLM\n"
            "        apiKeyEnv: OPENAI_API_KEY\n"
            "        api: openai-completions\n"
            f"        baseURL: {_yaml_str(base_url)}\n"
            "        models:\n"
            f"          - id: {_yaml_str(model_id)}\n"
            f"            name: {_yaml_str(model_id)}\n"
            "            contextWindow: 128000\n"
            "            maxTokens: 8192\n"
            "- id: agent-default-model\n"
            "  name: '@deepseek-ai/dsh-agent-default-model'\n"
            "  config:\n"
            "    provider: grokbot-llm\n"
            f"    model: {_yaml_str(model_id)}\n"
            "- id: system-prompt\n"
            "  name: '@deepseek-ai/dsh-system-prompt'\n"
            "  config:\n"
            f"    personaPrefix: {_yaml_str(persona)}\n"
            "- insert:\n"
            + "\n".join(insert_blocks)
            + "\n"
        )
        patch_path.write_text(yaml_doc, encoding="utf-8")
        return patch_path

    async def run_headless(
        self,
        *,
        prompt: str,
        bot_name: str,
        bot_persona: str,
        on_progress: Callable[[str], None] | None = None,
        cancel_event: asyncio.Event | None = None,
        timeout_sec: float = 180.0,
    ) -> dict[str, Any]:
        """Runs a task through `@deepseek-ai/dsh --profile headless`, scanning new workspace artifacts."""
        exe, base_args, source = self._find_dsh_command()
        if not exe:
            return {
                "ok": False,
                "fallback": True,
                "error": "本地尚未安装 @deepseek-ai/dsh，已自动切换至内置 MCP+browser-use 引擎执行。",
            }

        cfg = self.planner.current_config()
        if not cfg.get("api_key"):
            return {"ok": False, "fallback": True, "error": "尚未配置大模型 API Key"}

        patch_path = self.write_overlay_patch(bot_name, bot_persona)
        ws_dir = self.settings.workspace_dir.resolve()
        artifacts_dir = ws_dir / "artifacts"
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        before_files = {p.resolve(): p.stat().st_mtime for p in artifacts_dir.rglob("*") if p.is_file()}

        env = {
            **os.environ,
            "PYTHONUTF8": "1",
            "DSH_HOME": str(self.dsh_home),
            "GROKBOT_GATEWAY_TOKEN": self.settings.api_token,
            "OPENAI_API_KEY": cfg["api_key"],
            "OPENAI_BASE_URL": cfg["base_url"],
            "DEEPSEEK_API_KEY": cfg["api_key"],
            "DEEPSEEK_BASE_URL": cfg["base_url"],
            "DSH_MODEL": cfg["model"],
        }
        if is_domestic(cfg["base_url"]):
            # Avoid Clash/system proxy interfering with Alibaba Bailian / DeepSeek domestic APIs
            env["NO_PROXY"] = "*"
            for pk in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
                env.pop(pk, None)

        redact = self.planner.db.vault.redact_secrets
        cmd = [
            exe,
            *base_args,
            "--profile",
            "headless",
            "--patch",
            str(patch_path),
            "--json",
            "--approval-policy",
            "never",
        ]
        if os.name == "nt":
            cmd.extend(["--permission-mode", "danger-full-access"])
        cmd.append(redact(prompt))
        t0 = time.perf_counter()
        output = {"stdout": "", "stderr": "", "final": "", "last_text": "", "final_error": ""}

        async def stream(reader, channel):
            buffer = ""
            while True:
                chunk = await reader.read(4096)
                if not chunk:
                    break
                buffer += decoder[channel].decode(chunk)
                lines = re.split(r"[\r\n]", buffer)
                buffer = lines.pop()
                for line in lines:
                    handle(line, channel)
                if len(buffer) > 65536:
                    buffer = buffer[-65536:]
            handle(buffer + decoder[channel].decode(b"", final=True), channel)

        def handle(line, channel):
            line = redact(re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", line).strip())
            if not line:
                return
            try:
                data = json.loads(line)
            except ValueError:
                data = None
            kind = str(data.get("type", "")) if isinstance(data, dict) else ""
            if kind in ("session", "status", "thinking"):
                return
            if kind in ("tool_call", "tool_start", "tool", "progress", "step", "phase", "tool_result"):
                label = str(data.get("name") or data.get("tool") or data.get("message") or kind)
            elif re.match(r"(?i)^(?:\[?(?:tool(?:[ _-]call)?|step|phase|progress|planning)\b|调用工具|正在规划|执行步骤)", line):
                label = line
            else:
                label = ""
            if label:
                if on_progress:
                    on_progress("DSH · " + label[:120])
                return
            if kind == "text" and isinstance(data, dict):
                txt = str(data.get("text") or "").strip()
                if txt:
                    output["last_text"] = txt
                return
            if kind in ("final", "result", "assistant") and isinstance(data, dict):
                reason = data.get("reason")
                if isinstance(reason, dict) and reason.get("kind") == "error":
                    err_obj = reason.get("error") or {}
                    output["final_error"] = str(err_obj.get("message") or err_obj or "DSH error")[:400]
                    return
                txt = str(data.get("content") or data.get("text") or data.get("result") or "").strip()
                if txt:
                    output["final"] = txt
                return
            output[channel] = (output[channel] + line + "\n")[-16000:]

        import codecs
        decoder = {k: codecs.getincrementaldecoder("utf-8")("replace") for k in ("stdout", "stderr")}
        proc = None
        tasks = []
        try:
            if cancel_event and cancel_event.is_set():
                return {"ok": False, "cancelled": True}
            proc = await asyncio.create_subprocess_exec(
                *cmd, cwd=str(ws_dir), env=env, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, start_new_session=os.name != "nt",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if on_progress:
                on_progress(f"DeepSeek Harness ({source}) 正在规划与执行…")
            tasks = [asyncio.create_task(stream(proc.stdout, "stdout")),
                     asyncio.create_task(stream(proc.stderr, "stderr")), asyncio.create_task(proc.wait())]
            pending = set(tasks)
            stop = asyncio.create_task(cancel_event.wait()) if cancel_event else None
            if stop:
                tasks.append(stop)
            async with asyncio.timeout(timeout_sec):
                while pending:
                    done, _ = await asyncio.wait(pending | ({stop} if stop else set()),
                                                 return_when=asyncio.FIRST_COMPLETED)
                    if stop in done:
                        return {"ok": False, "cancelled": True}
                    for task in done:
                        task.result()
                    pending.difference_update(done)
        except TimeoutError:
            return {"ok": False, "fallback": True, "error": "DSH 执行超时"}
        except Exception as exc:
            return {"ok": False, "fallback": True, "error": redact(f"DSH 启动或读取失败：{exc}")}
        finally:
            if proc and proc.returncode is None:
                if os.name == "nt":
                    killer = await asyncio.create_subprocess_exec(
                        "taskkill", "/F", "/T", "/PID", str(proc.pid),
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        creationflags=subprocess.CREATE_NO_WINDOW)
                    if await killer.wait() and proc.returncode is None:
                        proc.kill()
                else:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                await proc.wait()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        out_txt = (output["final"] or output["last_text"] or output["stdout"]).strip()
        err_txt = (output["final_error"] or output["stderr"]).strip()
        if proc.returncode != 0 or output["final_error"] or not out_txt:
            return {
                "ok": False,
                "fallback": True,
                "error": f"DSH 退出码 {proc.returncode}：{(err_txt or out_txt)[-240:]}",
            }

        new_files: list[Path] = []
        for p in artifacts_dir.rglob("*"):
            if p.is_file():
                rp = p.resolve()
                if rp not in before_files or p.stat().st_mtime > before_files[rp]:
                    new_files.append(rp)

        return {
            "ok": True,
            "engine": "dsh",
            "model": cfg["model"],
            "elapsed_sec": round(time.perf_counter() - t0, 1),
            "content": out_txt[-12000:],
            "new_files": new_files,
        }

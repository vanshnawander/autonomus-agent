"""One-shot answers from Claude through the logged-in Claude Code CLI.

Lets the controller and the reading assistant run on the user's Claude plan,
with no API key. A call has no tools, loads no user settings, plugins or MCP servers, and is not saved.
"""
from __future__ import annotations

import asyncio
import json
import os
import shlex
import shutil
import subprocess
import tempfile
from typing import AsyncIterator, Optional

PREFIX = "claude-"
TIMEOUT_S = 60
STREAM_TIMEOUT_S = 240


def available(command: str) -> bool:
    return shutil.which(shlex.split(command)[0]) is not None


def _environment() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_CODE_") and k != "CLAUDECODE"}


def _arguments(command: str, model: str) -> list[str]:
    return [
        *shlex.split(command), "-p", "--model", model, "--effort", "low", "--tools", "", "--setting-sources", "",
        "--strict-mcp-config", "--no-session-persistence",
    ]


def _counts(model: str, usage: dict) -> dict:
    return {
        "model": model, "input": int(usage.get("input_tokens") or 0),
        "cache_write": int(usage.get("cache_creation_input_tokens") or 0),
        "cache_read": int(usage.get("cache_read_input_tokens") or 0),
        "output": int(usage.get("output_tokens") or 0), "requests": 1,
    }


def complete(command: str, model: str, system: str, user: str) -> tuple[str, Optional[dict]]:
    """Return (text, token counts). Raises RuntimeError with the CLI's own message."""
    argv = [*_arguments(command, model), "--output-format", "json", "--system-prompt", system]
    try:
        done = subprocess.run(argv, input=user, capture_output=True, text=True, timeout=TIMEOUT_S,
                              cwd=tempfile.gettempdir(), env=_environment())
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"claude gave no answer in {TIMEOUT_S} s") from None
    try:
        reply = json.loads(done.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"claude exited {done.returncode}: {(done.stderr or done.stdout).strip()[:300]}") from None
    if reply.get("is_error") or not isinstance(reply.get("result"), str):
        raise RuntimeError(f"claude: {str(reply.get('result') or reply.get('subtype'))[:300]}")
    return reply["result"], _counts(model, reply.get("usage") or {})


async def stream(command: str, model: str, system: str, user: str) -> AsyncIterator[tuple[str, Optional[dict]]]:
    """Yield (text piece, None) as it is written, then ("", token counts).

    The system prompt may hold a whole paper, more than one command-line
    argument can carry, so it goes through a private temporary file. Closing the
    generator stops the CLI.
    """
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", prefix="assistant-") as prompt:
        prompt.write(system)
        prompt.flush()
        try:
            process = await asyncio.create_subprocess_exec(
                *_arguments(command, model), "--output-format", "stream-json", "--include-partial-messages", "--verbose",
                "--system-prompt-file", prompt.name, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT, cwd=tempfile.gettempdir(), env=_environment(), limit=16 * 1024 * 1024)
        except OSError as exc:
            raise RuntimeError(f"could not start Claude Code: {exc}") from None
        other = ""
        try:
            async with asyncio.timeout(STREAM_TIMEOUT_S):
                process.stdin.write(user.encode("utf-8"))
                await process.stdin.drain()
                process.stdin.close()
                async for raw in process.stdout:
                    try:
                        event = json.loads(raw)
                    except json.JSONDecodeError:
                        other += raw.decode("utf-8", "replace")
                        continue
                    if event.get("type") == "stream_event":
                        delta = (event.get("event") or {}).get("delta") or {}
                        if delta.get("type") == "text_delta" and delta.get("text"):
                            yield delta["text"], None
                    elif event.get("type") == "result":
                        if event.get("is_error"):
                            raise RuntimeError(f"claude: {str(event.get('result') or event.get('subtype'))[:300]}")
                        yield "", _counts(model, event.get("usage") or {})
                        return
            raise RuntimeError(f"claude stopped without an answer: {other.strip()[:300]}")
        except TimeoutError:
            raise RuntimeError(f"claude gave no complete answer in {STREAM_TIMEOUT_S} s") from None
        except (BrokenPipeError, ConnectionResetError):
            raise RuntimeError(f"claude stopped early: {other.strip()[:300]}") from None
        finally:
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await asyncio.shield(process.wait())

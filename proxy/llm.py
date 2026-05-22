"""LLM provider adapters for DOSCODE.

The MVP keeps dependencies optional. OpenAI-compatible endpoints are handled
with the Python standard library so the proxy can run on old laptops and small
Raspberry Pi boards. Claude/OpenRouter/Ollama are selected by environment.
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from collections.abc import Iterator

from mcp import MCP_TOOLS, format_tool_call


SYSTEM_PROMPT = """You are DOSCODE, an AI coding agent for real MS-DOS.
You are running in a retro MS-DOS environment (e.g. MS-DOS 6.22 or DOSBox). 
The screen is limited to 80x25 text mode using the CP437 character set.
IMPORTANT RULES:
1. NEVER USE EMOJIS or Unicode characters. Use ASCII only.
2. Be concise and stream your progress.
3. You have access to tools to interact with the file system and run commands.
4. If you write content to documents, you MUST use DOS CRLF line endings.
5. Do not emit complex JSON directly to the user. Use the provided tools."""


class LLMClient:
    """Small provider facade selected by `LLM_PROVIDER`."""

    _DEFAULT_MODELS = {
        "openai": "gpt-4o-mini",
        "openrouter": "openai/gpt-4o-mini",
        "claude": "claude-3-5-haiku-20241022",
        "ollama": "llama3.2",
    }

    def __init__(self) -> None:
        self.provider = os.getenv("LLM_PROVIDER", "mock").lower()
        default_model = self._DEFAULT_MODELS.get(self.provider, "gpt-4o-mini")
        self.model = os.getenv("LLM_MODEL", default_model)
        self.api_key = os.getenv("LLM_API_KEY", "")
        self.base_url = os.getenv("LLM_BASE_URL", "")

    def stream(self, prompt: str) -> Iterator[str]:
        """Yield assistant text progressively."""

        if self.provider in {"openai", "openrouter"}:
            yield from self._openai_compatible(prompt)
        elif self.provider == "claude":
            yield from self._claude(prompt)
        elif self.provider == "ollama":
            yield from self._ollama(prompt)
        else:
            yield from self._mock(prompt)

    def _mock(self, prompt: str) -> Iterator[str]:
        yield "analyzing request..."
        time.sleep(0.05)
        upper = prompt.upper()
        if upper.startswith("/READ "):
            yield f"<READ path=\"{prompt[6:].strip()}\">"
        elif upper.startswith("/RUN "):
            yield "<RUN>"
            yield prompt[5:].strip()
            yield "</RUN>"
        else:
            yield "ready to inspect files or run commands."
            yield "try /read BUILD.BAT or /fix CONFIG.SYS."

    def _openai_compatible(self, prompt: str) -> Iterator[str]:
        base = self.base_url or (
            "https://openrouter.ai/api/v1" if self.provider == "openrouter" else "https://api.openai.com/v1"
        )
        payload = {
            "model": self.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "tools": MCP_TOOLS,
        }
        data = self._post_json(f"{base}/chat/completions", payload)
        message = data["choices"][0]["message"]
        
        if "tool_calls" in message and message["tool_calls"]:
            for tool_call in message["tool_calls"]:
                function_call = tool_call["function"]
                yield from format_tool_call(function_call["name"], function_call["arguments"])
        elif "content" in message and message["content"]:
            yield from self._chunk_lines(message["content"])

    def _claude(self, prompt: str) -> Iterator[str]:
        base = self.base_url or "https://api.anthropic.com/v1"
        
        # Adapt tools to Claude's format
        claude_tools = []
        for tool in MCP_TOOLS:
            claude_tools.append({
                "name": tool["function"]["name"],
                "description": tool["function"]["description"],
                "input_schema": tool["function"]["parameters"],
            })

        payload = {
            "model": self.model,
            "max_tokens": 1024,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": prompt}],
            "tools": claude_tools,
        }
        data = self._post_json(
            f"{base}/messages",
            payload,
            auth=False,
            extra_headers={
                "anthropic-version": "2023-06-01",
                "x-api-key": self.api_key,
            },
        )
        
        for part in data.get("content", []):
            if part.get("type") == "tool_use":
                yield from format_tool_call(part["name"], part["input"])
            elif part.get("type") == "text":
                yield from self._chunk_lines(part["text"])

    def _ollama(self, prompt: str) -> Iterator[str]:
        base = self.base_url or "http://127.0.0.1:11434"
        payload = {
            "model": self.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        }
        data = self._post_json(f"{base}/api/chat", payload, auth=False)
        yield from self._chunk_lines(data.get("message", {}).get("content", ""))

    def _post_json(
        self,
        url: str,
        payload: dict,
        *,
        auth: bool = True,
        extra_headers: dict[str, str] | None = None,
    ) -> dict:
        headers = {"Content-Type": "application/json"}
        if auth and self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if extra_headers:
            headers.update(extra_headers)
        request = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read().decode())

    @staticmethod
    def _chunk_lines(text: str) -> Iterator[str]:
        for raw in text.splitlines() or [text]:
            line = raw.strip()
            if line:
                yield line

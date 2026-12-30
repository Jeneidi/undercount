"""Claude Code in print mode as a LangChain chat model, so the benchmark can run on a subscription login.

Safe mode matters: without it your own hooks, plugins and CLAUDE.md leak into every prompt.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
import time

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class ClaudeCLI(BaseChatModel):
    model: str = "claude-haiku-5-5"
    tries: int = 4

    @property
    def _llm_type(self) -> str:
        return "claude-cli"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        system = "\n\n".join(str(m.text) for m in messages if isinstance(m, SystemMessage))
        turns = [m for m in messages if not isinstance(m, SystemMessage)]
        if len(turns) == 1:
            prompt = str(turns[0].text)
        else:  # print mode takes one prompt, so earlier turns are written out
            prompt = "\n\n".join(f"<{'you' if isinstance(m, AIMessage) else 'user'}>\n{m.text}\n</{'you' if isinstance(m, AIMessage) else 'user'}>" for m in turns) + "\n\nWrite your next reply."
        cmd = ["claude", "-p", "--model", self.model, "--output-format", "json", "--tools", "", "--safe-mode", "--strict-mcp-config",
               "--disable-slash-commands", "--no-session-persistence", "--system-prompt", system]
        error = ""
        for attempt in range(self.tries):
            try:
                with tempfile.TemporaryDirectory() as empty:
                    p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=300, cwd=empty)
                d = json.loads(p.stdout[p.stdout.index("{"):])
                if d.get("is_error") or not d.get("result"):
                    raise ValueError(str(d.get("result") or d.get("subtype"))[:300])
                u = d["usage"]
                n_in, n_out = u["input_tokens"] + u["cache_creation_input_tokens"] + u["cache_read_input_tokens"], u["output_tokens"]
                reply = AIMessage(d["result"], usage_metadata={"input_tokens": n_in, "output_tokens": n_out, "total_tokens": n_in + n_out})
                return ChatResult(generations=[ChatGeneration(message=reply)])
            except (subprocess.TimeoutExpired, ValueError, KeyError) as e:
                error = f"{type(e).__name__}: {str(e)[:300]}"
                time.sleep(5 * 2 ** attempt)
        raise RuntimeError(error)

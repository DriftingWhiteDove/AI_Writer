"""Multi-provider API wrapper (Anthropic / DeepSeek)."""

import os
import time
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_TOTAL_INPUT = 0
_TOTAL_OUTPUT = 0


def _load_config():
    cfg_path = Path(__file__).resolve().parents[2] / "config.json"
    if cfg_path.exists():
        return json.loads(cfg_path.read_text(encoding="utf-8"))
    return {}


def _get_env_key(name: str) -> str:
    key = os.getenv(name)
    if key:
        return key
    env_path = Path(__file__).resolve().parents[2] / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if line.startswith(f"{name}="):
                return line.split("=", 1)[1].strip()
    return ""


def call(system_prompt: str, user_prompt: str, model=None, max_tokens=None, temperature=None) -> str:
    """Call the configured provider and return text."""
    global _TOTAL_INPUT, _TOTAL_OUTPUT

    cfg = _load_config()
    provider = cfg.get("provider", "anthropic").lower()

    if provider == "deepseek":
        return _call_deepseek(system_prompt, user_prompt, model, max_tokens, temperature, cfg)
    else:
        return _call_anthropic(system_prompt, user_prompt, model, max_tokens, temperature, cfg)


def _call_anthropic(system_prompt, user_prompt, model, max_tokens, temperature, cfg):
    global _TOTAL_INPUT, _TOTAL_OUTPUT
    from anthropic import Anthropic

    key = _get_env_key("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY not found. Set it in .env or environment variables.")
    client = Anthropic(api_key=key)

    model = model or cfg.get("api", {}).get("model", "claude-sonnet-4-6")
    max_tokens = max_tokens or cfg.get("api", {}).get("max_tokens", 4096)
    temperature = temperature or cfg.get("api", {}).get("temperature", 0.8)

    last_err = None
    for attempt in range(3):
        try:
            resp = client.messages.create(
                model=model,
                max_tokens=max_tokens,
                temperature=temperature,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )
            _TOTAL_INPUT += resp.usage.input_tokens
            _TOTAL_OUTPUT += resp.usage.output_tokens
            text = "".join(b.text for b in resp.content if b.type == "text")
            logger.info("Anthropic OK: %d in + %d out", resp.usage.input_tokens, resp.usage.output_tokens)
            return text
        except Exception as e:
            last_err = e
            logger.warning("Anthropic attempt %d failed: %s", attempt + 1, e)
            time.sleep(2 ** attempt)
    raise RuntimeError(f"Anthropic API failed after 3 retries: {last_err}")


def _call_deepseek(system_prompt, user_prompt, model, max_tokens, temperature, cfg):
    global _TOTAL_INPUT, _TOTAL_OUTPUT
    from openai import OpenAI

    key = _get_env_key("DEEPSEEK_API_KEY")
    if not key:
        raise RuntimeError("DEEPSEEK_API_KEY not found. Set it in .env or environment variables.")
    client = OpenAI(api_key=key, base_url="https://api.deepseek.com")

    model = model or cfg.get("deepseek", {}).get("model", "deepseek-chat")
    max_tokens = max_tokens or cfg.get("deepseek", {}).get("max_tokens", 8192)
    temperature = temperature or cfg.get("deepseek", {}).get("temperature", 0.8)

    last_err = None
    for attempt in range(3):
        try:
            resp = client.chat.completions.create(
                model=model,
                max_tokens=max_tokens,
                temperature=temperature,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            choice = resp.choices[0]
            _TOTAL_INPUT += resp.usage.prompt_tokens
            _TOTAL_OUTPUT += resp.usage.completion_tokens
            logger.info("DeepSeek OK: %d in + %d out", resp.usage.prompt_tokens, resp.usage.completion_tokens)
            return choice.message.content
        except Exception as e:
            last_err = e
            logger.warning("DeepSeek attempt %d failed: %s", attempt + 1, e)
            time.sleep(2 ** attempt)
    raise RuntimeError(f"DeepSeek API failed after 3 retries: {last_err}")


def cost_summary() -> str:
    """Return cost estimate string."""
    cfg = _load_config()
    provider = cfg.get("provider", "anthropic").lower()

    if provider == "deepseek":
        in_rate = 0.27
        out_rate = 1.10
        unit = "M"
    else:
        in_rate = 3.0
        out_rate = 15.0
        unit = "M"

    in_cost = (_TOTAL_INPUT / 1_000_000) * in_rate
    out_cost = (_TOTAL_OUTPUT / 1_000_000) * out_rate
    return (
        f"Total API ({provider}): {_TOTAL_INPUT:,} in / {_TOTAL_OUTPUT:,} out — "
        f"~${in_cost + out_cost:.2f}"
    )

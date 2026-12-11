"""OpenAI 兼容 Chat Completions 客户端（仅依赖 requests，便于对接任意兼容端点）。"""
from __future__ import annotations

import base64
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import requests

from .config import get_api_key


class LLMError(RuntimeError):
    pass


def chat(messages: List[Dict[str, Any]], llm_cfg: Dict[str, Any],
         json_mode: bool = True) -> str:
    """调用 /chat/completions，返回首条消息文本。

    部分兼容端点不支持 response_format，遇到此类 400 会自动降级重试一次。
    """
    api_key = get_api_key(llm_cfg)
    endpoint = llm_cfg["base_url"].rstrip("/") + "/chat/completions"
    payload: Dict[str, Any] = {
        "model": llm_cfg["model"],
        "messages": messages,
        "temperature": llm_cfg.get("temperature", 0.2),
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    timeout = llm_cfg.get("timeout", 180)

    for attempt in (1, 2):
        try:
            resp = requests.post(endpoint, json=payload, headers=headers, timeout=timeout)
        except requests.RequestException as e:
            raise LLMError(f"LLM 请求失败: {e}") from e
        if resp.status_code == 400 and json_mode and "response_format" in resp.text:
            payload.pop("response_format", None)
            json_mode = False
            continue
        if resp.status_code != 200:
            raise LLMError(f"LLM 接口返回 {resp.status_code}: {resp.text[:500]}")
        try:
            return resp.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, ValueError) as e:
            raise LLMError(f"LLM 响应结构异常: {e}") from e
    raise LLMError("LLM 请求重试后仍失败")


def extract_json(text: str) -> Dict[str, Any]:
    """从模型输出中提取 JSON 对象（容忍代码围栏与前后缀说明文字）。"""
    cleaned = re.sub(r"```(?:json)?", "", text or "").strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise LLMError("模型输出中未找到 JSON 对象")
    try:
        return json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError as e:
        raise LLMError(f"JSON 解析失败: {e}") from e


def vision_content(text: str, frames: Optional[List[Tuple[float, str]]] = None) -> List[Dict[str, Any]]:
    """构建多模态 user content：文本 + 关键帧（base64 data URL）。"""
    content: List[Dict[str, Any]] = [{"type": "text", "text": text}]
    for t, path in frames or []:
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        content.append({"type": "text", "text": f"关键帧 @ {t:.2f}s:"})
        content.append({"type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    return content

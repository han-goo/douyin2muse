"""角色三视图定模：提示词构建、一致性锁定规则、可选的定模图生成。

三视图（正面/侧面/背面）是 Muse 复刻时防止人物走偏的关键：
先按提示词生成定模图并锁定，之后所有镜头都必须引用定模图。
"""
from __future__ import annotations

import base64
import os
from typing import Any, Dict, List

import requests

from .config import get_api_key
from .schema import Character, Storyboard

THREE_VIEW_TEMPLATE = (
    "角色定模三视图（character reference sheet）：{name}。{appearance}。"
    "同一画面内从左到右并排三个全身视图：正面、正侧面、背面，A-pose 自然站姿，"
    "三个视图的身高比例、发型、服装、配色完全一致，纯白背景，角色设定图排版，"
    "{style}，高清细节，画面中不出现任何文字标注。"
)

DEFAULT_LOCK_NOTES = (
    "所有镜头生成时必须引用该角色三视图定模图；发型、发色、瞳色、服装、配饰与身体比例不得改变；"
    "如剧情要求换装，须在该镜头显式声明并另行更新定模图，不得静默漂移。"
)


def build_three_view_prompt(ch: Character, style: str) -> str:
    return THREE_VIEW_TEMPLATE.format(name=ch.name or ch.id,
                                      appearance=ch.appearance, style=style)


def ensure_character_locks(sb: Storyboard) -> None:
    """为每个角色补全三视图提示词与锁定规则（幂等）。"""
    for ch in sb.characters:
        if not ch.three_view_prompt:
            ch.three_view_prompt = build_three_view_prompt(ch, sb.style_guide.style)
        if not ch.lock_notes:
            ch.lock_notes = DEFAULT_LOCK_NOTES


def generate_sheets(sb: Storyboard, image_cfg: Dict[str, Any], out_dir: str) -> List[str]:
    """可选：调用 OpenAI 兼容 /images/generations 直接产出三视图定模图。

    返回生成的图片路径列表；接口不可用时抛出异常由上层提示（提示词仍在脚本包中）。
    """
    api_key = get_api_key(image_cfg)
    endpoint = image_cfg["base_url"].rstrip("/") + "/images/generations"
    os.makedirs(out_dir, exist_ok=True)
    paths: List[str] = []
    for ch in sb.characters:
        payload = {"model": image_cfg.get("model", "gpt-image-1"),
                   "prompt": ch.three_view_prompt,
                   "size": image_cfg.get("size", "1536x1024"), "n": 1}
        resp = requests.post(endpoint, json=payload, timeout=300,
                             headers={"Authorization": f"Bearer {api_key}"})
        if resp.status_code != 200:
            raise RuntimeError(f"三视图生成接口返回 {resp.status_code}: {resp.text[:300]}")
        item = (resp.json().get("data") or [{}])[0]
        dest = os.path.join(out_dir, f"{ch.id}_{ch.name or 'character'}_三视图.png")
        if item.get("b64_json"):
            with open(dest, "wb") as f:
                f.write(base64.b64decode(item["b64_json"]))
        elif item.get("url"):
            r = requests.get(item["url"], timeout=120)
            r.raise_for_status()
            with open(dest, "wb") as f:
                f.write(r.content)
        else:
            raise RuntimeError("图像接口未返回 b64_json 或 url")
        paths.append(dest)
    return paths

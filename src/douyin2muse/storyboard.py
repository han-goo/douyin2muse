"""分镜脚本生成：转写文本 + 关键帧 → 高确定性结构化分镜（LLM）。

确定性保障：
- 台词逐字保留、时间轴以 ASR 时间戳为准，禁止虚构情节；
- 无法从素材确认的画面细节显式标注 uncertain；
- 严格 JSON Schema + 程序校验，校验失败自动带错误信息重试一次。
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from .characters import ensure_character_locks
from .llm import LLMError, chat, extract_json, vision_content
from .schema import Storyboard, StyleGuide, storyboard_from_dict, validate_storyboard
from .transcribe import Segment

SYSTEM_PROMPT = """你是一名资深动画分镜师。任务：把一条短视频的转写文本与关键帧，还原成一份"高确定性"的完整分镜脚本，供视频生成 Agent 以动漫风格复刻原片。

铁律（违反任何一条都视为失败）：
1. 忠实复刻：剧情、事件顺序、台词必须与原片一致；台词逐字保留，不得改写、增删情节。
2. 时间轴：镜头 start/end 以转写时间戳为准，结合关键帧的切镜时间划分镜头；镜头按时间升序、互不重叠，覆盖全片。
3. 画面描述：action 描述原片实际画面与动作；visual_prompt 是动漫风格重绘提示词，构图/动作/情绪与原片一致，且自包含（写明景别、运镜、光线、环境），出镜角色用其 ID 指代并简述外观锚点。
4. 不确定就标注：仅凭转写文本无法确认的画面细节，设 uncertain=true，action 中写明"（画面细节为推测）"；禁止把猜测当事实。
5. 角色：为主要角色建立稳定 ID（C1、C2...），appearance 写可锁定的外观规格（年龄段/发型发色/瞳色/服装/配饰/体型）；从画面确认的细节直接写，推测的细节加"（推测）"。旁白/画外音的台词 character_id 固定为"旁白"。
6. 场景：为每个独立场景建立 ID（SC1、SC2...），镜头必须引用已定义的场景与角色 ID。
7. 只输出一个 JSON 对象，不要输出任何解释文字或代码围栏。

JSON 结构（字段名与类型必须完全一致）：
{
  "synopsis": "一句话剧情梗概",
  "characters": [
    {"id": "C1", "name": "角色名或代称", "role": "主角", "appearance": "外观锁定描述", "personality": "性格", "voice": "声线描述"}
  ],
  "scenes": [
    {"id": "SC1", "location": "地点", "time_of_day": "时间段", "mood": "情绪基调", "description": "场景视觉描述"}
  ],
  "shots": [
    {"id": "S01", "scene_id": "SC1", "start": 0.0, "end": 5.0,
     "shot_size": "全景", "camera": "固定",
     "character_ids": ["C1"], "action": "原片画面动作",
     "visual_prompt": "动漫风格画面生成提示词",
     "dialogue": [{"character_id": "C1", "line": "逐字台词", "emotion": "情绪"}],
     "audio": "音效/环境声/BGM提示", "transition": "cut", "uncertain": false}
  ]
}

字段取值约定：shot_size ∈ {远景, 全景, 中景, 近景, 特写}；camera ∈ {固定, 推, 拉, 摇, 移, 跟, 升, 降}；transition ∈ {cut, dissolve, fade}；时间单位为秒。无台词的镜头 dialogue 为空数组。"""


def _build_user_text(segments: List[Segment], meta: Dict[str, Any],
                     frames: Optional[List[Tuple[float, str]]], vision: bool) -> str:
    lines = [
        "【原片信息】",
        f"标题: {meta.get('title') or '（未知）'}",
        f"作者: {meta.get('author') or '（未知）'}",
        f"时长: {meta.get('duration') or '（未知）'} 秒",
        "",
        "【转写文本（含时间戳，秒）】",
    ]
    lines += [s.to_line() for s in segments] or ["（无语音内容，请仅依据关键帧划分镜头）"]
    if frames and not vision:
        lines += ["", "【关键帧时间点（秒，未提供图像）】", ", ".join(f"{t:.2f}" for t, _ in frames)]
    if not vision:
        lines += ["", "（本次未提供关键帧图像，所有画面细节均需标注 uncertain=true）"]
    lines += ["", "请输出符合系统指令的完整分镜 JSON。"]
    return "\n".join(lines)


def generate_storyboard(segments: List[Segment],
                        frames: Optional[List[Tuple[float, str]]],
                        meta: Dict[str, Any],
                        cfg: Dict[str, Any]) -> Storyboard:
    llm_cfg = cfg["llm"]
    style_cfg = cfg.get("style", {})
    style_guide = StyleGuide(
        style=style_cfg.get("anime_style", "日式2D动漫风格"),
        aspect_ratio=style_cfg.get("aspect_ratio", "9:16"),
        fps=int(style_cfg.get("fps", 24)),
        negative_prompt=style_cfg.get("negative_prompt", ""),
    )
    vision = bool(llm_cfg.get("vision", True)) and bool(frames)
    user_text = _build_user_text(segments, meta, frames, vision)
    user_content: Any = (vision_content(user_text, frames) if vision else user_text)
    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]

    last_errors: List[str] = []
    for attempt in (1, 2):
        raw = chat(messages, llm_cfg, json_mode=True)
        try:
            data = extract_json(raw)
            sb = storyboard_from_dict(data, meta=meta, style_guide=style_guide)
            last_errors = validate_storyboard(sb)
        except (LLMError, KeyError, TypeError, ValueError) as e:
            last_errors = [f"输出解析失败: {e}"]
            sb = None
        if sb is not None and not last_errors:
            if not vision:
                for shot in sb.shots:
                    shot.uncertain = True
            ensure_character_locks(sb)
            return sb
        # 带错误信息重试一次
        messages += [
            {"role": "assistant", "content": raw},
            {"role": "user", "content": "你的输出未通过程序校验，错误如下：\n"
             + "\n".join(f"- {e}" for e in last_errors)
             + "\n请修正后重新输出完整 JSON（仍然只输出 JSON）。"},
        ]
    raise LLMError("分镜生成两次均未通过校验：\n" + "\n".join(last_errors))

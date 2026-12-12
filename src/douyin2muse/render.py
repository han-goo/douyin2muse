"""脚本包渲染：同一份 Storyboard 数据 → 人类可读文档 + Muse 生成指令包。"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List

from .schema import NARRATOR, Storyboard


def _source_label(meta: Dict[str, Any]) -> str:
    source = meta.get("share_url_input") or meta.get("source") or "本地视频"
    labels = {"transcript": "外部转写稿", "local_video": "本地视频",
              "douyin_share": "抖音分享链接", "mock": "离线演示"}
    return labels.get(source, source)


def render_storyboard_md(sb: Storyboard) -> str:
    """人类可读的完整分镜脚本文档。"""
    m = sb.meta
    lines = [
        "# 分镜脚本",
        "",
        f"- 来源: {_source_label(m)}",
        f"- 标题: {m.get('title') or '（未知）'}",
        f"- 作者: {m.get('author') or '（未知）'}",
        f"- 总时长: {sb.total_duration}s ｜ 镜头数: {len(sb.shots)} ｜ 画幅: {sb.style_guide.aspect_ratio}",
        "",
        "## 剧情梗概",
        "",
        sb.synopsis,
        "",
        "## 角色",
        "",
        "| ID | 名称 | 定位 | 外观锁定 |",
        "| --- | --- | --- | --- |",
    ]
    for c in sb.characters:
        lines.append(f"| {c.id} | {c.name} | {c.role} | {c.appearance} |")
    lines += ["", "## 场景", ""]
    for s in sb.scenes:
        lines.append(f"- **{s.id}** {s.location} ｜ {s.time_of_day} ｜ {s.mood} —— {s.description}")
    lines += ["", "## 分镜表", ""]
    for shot in sb.shots:
        flag = " ⚠️画面细节待确认" if shot.uncertain else ""
        lines += [
            f"### {shot.id} ｜ {shot.start:.2f}s–{shot.end:.2f}s（{shot.duration}s）{flag}",
            "",
            f"- 场景: {shot.scene_id} ｜ 景别: {shot.shot_size} ｜ 运镜: {shot.camera} ｜ 转场: {shot.transition}",
            f"- 出镜: {', '.join(shot.character_ids) or '（空镜）'}",
            f"- 画面: {shot.action}",
        ]
        for d in shot.dialogue:
            who = d.character_id
            if who != NARRATOR:
                ch = next((c for c in sb.characters if c.id == who), None)
                who = f"{ch.name}({ch.id})" if ch else who
            lines.append(f"- 台词: {who}「{d.line}」（{d.emotion}）")
        if shot.audio:
            lines.append(f"- 声音: {shot.audio}")
        lines += [f"- 画面提示词: {shot.visual_prompt}", ""]
    return "\n".join(lines)


def render_characters_md(sb: Storyboard) -> str:
    """角色定模卡：外观规格 + 三视图提示词 + 锁定规则。"""
    lines = [
        "# 角色定模卡（三视图）",
        "",
        "> 生成顺序：**先定模，后分镜**。每个角色先按下方提示词生成三视图定模图并确认锁定，",
        "> 之后所有镜头生成必须引用定模图，防止人物走偏。",
        "",
    ]
    for c in sb.characters:
        lines += [
            f"## {c.id} · {c.name}（{c.role}）",
            "",
            f"- 外观锁定: {c.appearance}",
            f"- 性格: {c.personality or '（未指定）'}",
            f"- 声线: {c.voice or '（未指定）'}",
            "",
            "**三视图生成提示词：**",
            "",
            "```text",
            c.three_view_prompt,
            "```",
            "",
            f"**锁定规则：** {c.lock_notes}",
            "",
        ]
    return "\n".join(lines)


def render_muse_prompt(sb: Storyboard) -> str:
    """Muse 交接指令包：可直接整体粘贴给 Muse 等视频生成 Agent。"""
    sg = sb.style_guide
    m = sb.meta
    lines = [
        "# Muse 动漫复刻生成指令包",
        "",
        "## 0. 任务目标",
        "",
        f"以动漫风格复刻以下短视频：**保留原片剧情、台词、节奏与镜头语言，角色与画面全部动漫化重绘**。",
        f"素材来源: {_source_label(m)} ｜ 标题: {m.get('title') or '（未知）'}",
        f"总时长 {sb.total_duration}s，共 {len(sb.shots)} 个镜头，画幅 {sg.aspect_ratio}，{sg.fps}fps。",
        "",
        f"剧情梗概：{sb.synopsis}",
        "",
        "## 1. 全局风格锁定（所有生成均须遵守）",
        "",
        f"- 风格: {sg.style}",
        f"- 画幅: {sg.aspect_ratio} ｜ 帧率: {sg.fps}fps",
        f"- 负面提示词: {sg.negative_prompt or '（无）'}",
        "- 全片色调、光线方向、角色外观必须跨镜头一致。",
        "",
        "## 2. 角色定模（第一步执行，先于任何镜头生成）",
        "",
        "为下列每个角色生成三视图定模图（正面/侧面/背面），确认无误后锁定为全片唯一角色参考：",
        "",
    ]
    for c in sb.characters:
        lines += [
            f"### {c.id} · {c.name}（{c.role}）",
            "",
            f"外观规格：{c.appearance}",
            "",
            "三视图提示词：",
            "```text",
            c.three_view_prompt,
            "```",
            "",
            f"锁定规则：{c.lock_notes}",
            "",
        ]
    lines += ["## 3. 场景设定", ""]
    for s in sb.scenes:
        lines.append(f"- **{s.id}** {s.location}（{s.time_of_day}，{s.mood}）：{s.description}")
    lines += [
        "",
        "同一场景 ID 的所有镜头必须保持空间布局、光线与色调一致。",
        "",
        "## 4. 分镜逐条生成指令（按顺序执行）",
        "",
    ]
    for shot in sb.shots:
        chars = ", ".join(shot.character_ids) or "无（空镜）"
        lines += [
            f"### {shot.id} ｜ {shot.start:.2f}s–{shot.end:.2f}s ｜ 时长 {shot.duration}s",
            "",
            f"- 场景: {shot.scene_id} ｜ 景别: {shot.shot_size} ｜ 运镜: {shot.camera} ｜ 转场到下一镜头: {shot.transition}",
            f"- 出镜角色: {chars}（必须引用第 2 节对应定模图）",
            f"- 画面内容: {shot.action}",
            "",
            "画面生成提示词：",
            "```text",
            shot.visual_prompt,
            "```",
            "",
        ]
        if shot.dialogue:
            lines.append("台词（逐字保留，口型对齐）：")
            for d in shot.dialogue:
                who = "旁白（画外音，无需口型）" if d.character_id == NARRATOR else d.character_id
                lines.append(f"- {who}：「{d.line}」 情绪: {d.emotion}")
            lines.append("")
        if shot.audio:
            lines += [f"声音设计：{shot.audio}", ""]
        lines += [f"生成约束：严格 {shot.duration}s；构图与动作忠实上述描述；禁止改变角色外观与场景设定。", ""]
        if shot.uncertain:
            lines += ["> ⚠️ 本镜头画面细节无法从原素材完全确认：允许在保持剧情与台词不变的前提下合理补全视觉细节。", ""]
    lines += [
        "## 5. 组装时间轴",
        "",
        "| 镜头 | 起(s) | 止(s) | 时长(s) | 转场 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for shot in sb.shots:
        lines.append(f"| {shot.id} | {shot.start:.2f} | {shot.end:.2f} | {shot.duration} | {shot.transition} |")
    lines += [
        "",
        f"按上表精确拼接，总时长 {sb.total_duration}s；台词与音效按各镜头时间点混音。",
        "",
        "## 6. 一致性校验清单（交付前逐项检查）",
        "",
        "- [ ] 每个镜头的角色与三视图定模一致（发型/发色/瞳色/服装/配饰/比例）",
        "- [ ] 同场景镜头的空间布局、光线方向、色调一致",
        "- [ ] 台词逐字一致，说话人正确，口型/旁白处理正确",
        "- [ ] 镜头时长与时间轴一致，总时长误差 < 0.5s",
        "- [ ] 全片无水印、字幕、文字残留（除非剧情需要）",
        "- [ ] 相邻镜头轴线关系合理，无跳轴",
        "",
    ]
    uncertain = [s.id for s in sb.shots if s.uncertain]
    if uncertain:
        lines += [f"不确定镜头（允许合理补全细节）：{', '.join(uncertain)}", ""]
    return "\n".join(lines)


def write_package(out_dir: str, sb: Storyboard, segments=None) -> List[str]:
    """写出完整脚本包，返回文件路径列表。"""
    os.makedirs(out_dir, exist_ok=True)
    files: Dict[str, str] = {
        "storyboard.json": json.dumps(sb.to_dict(), ensure_ascii=False, indent=2),
        "storyboard.md": render_storyboard_md(sb),
        "characters.md": render_characters_md(sb),
        "muse_prompt.md": render_muse_prompt(sb),
        "meta.json": json.dumps(sb.meta, ensure_ascii=False, indent=2),
    }
    if segments:
        files["transcript.txt"] = "\n".join(s.to_line() for s in segments)
    paths = []
    for name, content in files.items():
        path = os.path.join(out_dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        paths.append(path)
    return paths

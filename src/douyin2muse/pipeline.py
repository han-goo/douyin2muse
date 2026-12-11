"""流水线编排：输入解析 → 视频获取 → 转写 → 关键帧 → 分镜生成 → 定模 → 脚本包输出。"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from . import __version__
from .characters import ensure_character_locks, generate_sheets
from .keyframes import extract_keyframes
from .render import write_package
from .schema import storyboard_from_dict, validate_storyboard, StyleGuide
from .share_parser import download_video, resolve_source
from .storyboard import generate_storyboard
from .transcribe import Segment, load_transcript_file, transcribe


def log(msg: str) -> None:
    print(f"[douyin2muse] {msg}", flush=True)


def run(source: Optional[str] = None,
        local_video: Optional[str] = None,
        mock: bool = False,
        output: str = "output",
        cfg: Optional[Dict[str, Any]] = None,
        from_transcript: Optional[str] = None,
        gen_sheets: bool = False) -> Dict[str, Any]:
    """执行完整流水线，返回结果摘要。"""
    from .config import load_config
    cfg = cfg or load_config()
    os.makedirs(output, exist_ok=True)
    meta: Dict[str, Any] = {"extracted_at": datetime.now(timezone.utc).isoformat(),
                            "tool": f"douyin2muse/{__version__}"}
    video_path: Optional[str] = None
    frames: List = []
    segments: List[Segment] = []

    # 1) 输入解析与视频获取
    if mock:
        from .mock_data import MOCK_META, MOCK_SEGMENTS, MOCK_STORYBOARD
        log("模式: mock 离线演示（原创故事《雨夜送伞》，不访问网络）")
        meta.update(MOCK_META)
        segments = list(MOCK_SEGMENTS)
        sb = storyboard_from_dict(
            MOCK_STORYBOARD, meta=meta,
            style_guide=StyleGuide(
                style=cfg["style"]["anime_style"],
                aspect_ratio=cfg["style"]["aspect_ratio"],
                fps=int(cfg["style"]["fps"]),
                negative_prompt=cfg["style"]["negative_prompt"],
            ),
        )
        errors = validate_storyboard(sb)
        if errors:
            raise RuntimeError("内置演示数据未通过校验: " + "; ".join(errors))
        ensure_character_locks(sb)
    else:
        if local_video:
            if not os.path.exists(local_video):
                raise FileNotFoundError(f"本地视频不存在: {local_video}")
            video_path = local_video
            meta.update({"source": "local_video", "local_video": local_video})
            log(f"模式: 本地视频 {local_video}")
        elif source:
            log("步骤 1/5: 解析抖音分享链接…")
            info = resolve_source(source, cfg["parse"])
            meta.update(info)
            meta["source"] = "douyin_share"
            log(f"  作品: {info.get('title') or info['aweme_id']} ｜ 作者: {info.get('author') or '未知'}")
            video_path = download_video(info["play_url"], os.path.join(output, "source.mp4"),
                                        user_agent=cfg["parse"]["user_agent"])
            log(f"  视频已下载: {video_path}")
        elif not from_transcript:
            raise ValueError("请提供抖音分享链接/文案，或 --local-video 本地视频，或 --mock 演示。")

        # 2) 转写
        if from_transcript:
            log(f"步骤 2/5: 读取外部转写稿 {from_transcript}（跳过 ASR）")
            segments = load_transcript_file(from_transcript, meta.get("duration"))
        elif video_path:
            log(f"步骤 2/5: 语音转写（backend={cfg['asr']['backend']}）…")
            segments = transcribe(video_path, cfg["asr"])
        log(f"  转写片段: {len(segments)} 条")

        # 3) 关键帧
        if video_path:
            log("步骤 3/5: 提取关键帧…")
            frames = extract_keyframes(video_path, os.path.join(output, "keyframes"),
                                       max_frames=cfg["keyframes"]["max_frames"],
                                       scene_threshold=cfg["keyframes"]["scene_threshold"])
            log(f"  关键帧: {len(frames)} 张")
        else:
            log("步骤 3/5: 无视频输入，跳过关键帧（画面细节将标注不确定）")

        # 4) 分镜生成
        log(f"步骤 4/5: LLM 生成完整分镜脚本（model={cfg['llm']['model']}）…")
        sb = generate_storyboard(segments, frames, meta, cfg)
        log(f"  分镜: {len(sb.shots)} 个镜头 ｜ 角色: {len(sb.characters)} ｜ 场景: {len(sb.scenes)}")

    # 5) 定模与输出
    log("步骤 5/5: 角色三视图定模 + 渲染脚本包…")
    ensure_character_locks(sb)
    sheet_paths: List[str] = []
    if gen_sheets and sb.characters:
        if not cfg["image"].get("enabled"):
            log("  提示: config.yaml 中 image.enabled=false，已跳过定模图生成（提示词已写入脚本包）")
        else:
            sheet_paths = generate_sheets(sb, cfg["image"], os.path.join(output, "character_sheets"))
            log(f"  定模图: {len(sheet_paths)} 张")
    files = write_package(output, sb, segments)
    log(f"完成 ✅ 脚本包已输出到 {os.path.abspath(output)}")
    return {
        "output_dir": os.path.abspath(output),
        "files": files + sheet_paths,
        "shots": len(sb.shots),
        "characters": len(sb.characters),
        "scenes": len(sb.scenes),
        "total_duration": sb.total_duration,
        "uncertain_shots": [s.id for s in sb.shots if s.uncertain],
    }

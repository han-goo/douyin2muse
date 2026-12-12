"""关键帧提取。先检测切镜时间，再按数量上限抽帧。"""
from __future__ import annotations

import math
import os
import re
import subprocess
import tempfile
from typing import List, Tuple


class FrameError(RuntimeError):
    pass


def validate_max_frames(value: int) -> None:
    if type(value) is not int or value < 1:
        raise FrameError("关键帧上限（--max-frames 或 keyframes.max_frames）必须是正整数。")


def probe_duration(video_path: str) -> float:
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration",
           "-of", "default=noprint_wrappers=1:nokey=1", video_path]
    try:
        out = subprocess.run(cmd, check=True, capture_output=True, timeout=60)
        duration = float(out.stdout.decode().strip())
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("视频时长无效")
        return duration
    except FileNotFoundError as e:
        raise FrameError("未找到 ffprobe（随 ffmpeg 一起安装）。") from e
    except (subprocess.SubprocessError, ValueError) as e:
        raise FrameError(f"读取视频时长失败: {e}") from e


def _grab_frame(video_path: str, t: float, dest: str) -> bool:
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-ss", f"{t:.3f}", "-i", video_path, "-frames:v", "1", "-q:v", "3", dest]
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=120)
        return os.path.exists(dest) and os.path.getsize(dest) > 0
    except FileNotFoundError as e:
        raise FrameError("未找到 ffmpeg，请安装后再提取关键帧。") from e
    except subprocess.SubprocessError:
        return False


def _frame_times(video_path: str, max_frames: int, scene_threshold: float) -> List[float]:
    if max_frames == 1:
        return [0.0]
    # 只读取切镜时间，避免为每次切镜写图后再丢弃大部分图片。
    times = {0.0}
    cmd = ["ffmpeg", "-hide_banner", "-i", video_path,
           "-vf", f"select='gt(scene,{scene_threshold})',showinfo",
           "-an", "-f", "null", "-"]
    try:
        proc = subprocess.run(cmd, check=True, capture_output=True, timeout=600)
        matches = re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)", proc.stderr.decode("utf-8", "ignore"))
        times.update(round(float(value), 2) for value in matches)
    except FileNotFoundError as e:
        raise FrameError("未找到 ffmpeg，请安装后再提取关键帧。") from e
    except subprocess.SubprocessError:
        pass  # 检测失败或超时则尝试均匀采样。

    if len(times) < min(3, max_frames):
        try:
            duration = probe_duration(video_path)
        except FrameError:
            duration = 0.0
        n = min(max_frames, max(3, int(duration // 3)))
        times.update(round(duration * i / n, 2) for i in range(1, n))

    ordered = sorted(times)
    if len(ordered) <= max_frames:
        return ordered
    return [ordered[round(i * (len(ordered) - 1) / (max_frames - 1))] for i in range(max_frames)]


def extract_keyframes(video_path: str, out_dir: str, max_frames: int = 12,
                      scene_threshold: float = 0.3) -> List[Tuple[float, str]]:
    """返回 [(时间秒, 图片路径)]，按时间升序，数量不超过 max_frames。"""
    validate_max_frames(max_frames)
    os.makedirs(out_dir, exist_ok=True)
    frames = []
    # 避免本轮未产出图片时误用输出目录中上一次视频的画面。
    with tempfile.TemporaryDirectory(dir=out_dir) as work:
        for i, t in enumerate(_frame_times(video_path, max_frames, scene_threshold)):
            name = "first.jpg" if i == 0 else f"scene_{i:03d}.jpg"
            staged = os.path.join(work, name)
            if _grab_frame(video_path, t, staged):
                dest = os.path.join(out_dir, name)
                os.replace(staged, dest)
                frames.append((t, dest))
    return frames

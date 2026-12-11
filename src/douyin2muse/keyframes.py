"""关键帧提取：ffmpeg 场景切换检测 + 均匀采样兜底。"""
from __future__ import annotations

import os
import re
import subprocess
from typing import List, Tuple


class FrameError(RuntimeError):
    pass


def probe_duration(video_path: str) -> float:
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration",
           "-of", "default=noprint_wrappers=1:nokey=1", video_path]
    try:
        out = subprocess.run(cmd, check=True, capture_output=True, timeout=60)
        return float(out.stdout.decode().strip())
    except FileNotFoundError as e:
        raise FrameError("未找到 ffprobe（随 ffmpeg 一起安装）。") from e
    except (subprocess.CalledProcessError, ValueError) as e:
        raise FrameError(f"读取视频时长失败: {e}") from e


def _grab_frame(video_path: str, t: float, dest: str) -> bool:
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-ss", f"{t:.3f}", "-i", video_path, "-frames:v", "1", "-q:v", "3", dest]
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=120)
        return os.path.exists(dest) and os.path.getsize(dest) > 0
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return False


def extract_keyframes(video_path: str, out_dir: str, max_frames: int = 12,
                      scene_threshold: float = 0.3) -> List[Tuple[float, str]]:
    """返回 [(时间秒, 图片路径)]，按时间升序，数量不超过 max_frames。"""
    os.makedirs(out_dir, exist_ok=True)
    frames: List[Tuple[float, str]] = []

    # 1) 场景切换检测：showinfo 输出中的 pts_time 即切镜时间点
    pattern = os.path.join(out_dir, "scene_%03d.jpg")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-i", video_path,
           "-vf", f"select='gt(scene,{scene_threshold})',showinfo",
           "-vsync", "vfr", "-q:v", "3", pattern]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=600)
        times = [float(x) for x in re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)",
                                              proc.stderr.decode("utf-8", "ignore"))]
        files = sorted(f for f in os.listdir(out_dir) if f.startswith("scene_"))
        for t, name in zip(times, files):
            frames.append((round(t, 2), os.path.join(out_dir, name)))
    except FileNotFoundError as e:
        raise FrameError("未找到 ffmpeg，请先安装（Ubuntu: apt install ffmpeg / macOS: brew install ffmpeg）。") from e
    except subprocess.TimeoutExpired:
        pass  # 检测超时则走均匀采样兜底

    # 2) 始终补一帧片头
    first = os.path.join(out_dir, "first.jpg")
    if _grab_frame(video_path, 0.0, first):
        frames.append((0.0, first))

    # 3) 切镜太少时均匀采样兜底
    if len(frames) < 3:
        try:
            duration = probe_duration(video_path)
        except FrameError:
            duration = 0.0
        if duration > 0:
            n = max(3, min(max_frames, int(duration // 3) or 3))
            for i in range(n):
                t = round(duration * i / n, 2)
                dest = os.path.join(out_dir, f"uniform_{i:03d}.jpg")
                if _grab_frame(video_path, t, dest):
                    frames.append((t, dest))

    # 去重、排序、限量（均匀保留）
    seen = set()
    uniq = []
    for t, p in sorted(frames, key=lambda x: x[0]):
        if p not in seen:
            seen.add(p)
            uniq.append((t, p))
    if len(uniq) > max_frames:
        idx = [round(i * (len(uniq) - 1) / (max_frames - 1)) for i in range(max_frames)]
        uniq = [uniq[i] for i in sorted(set(idx))]
    return uniq

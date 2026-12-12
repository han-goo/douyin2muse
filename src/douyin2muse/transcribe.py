"""语音转写：faster-whisper 本地 / OpenAI 兼容云端 / mock 离线演示。"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import requests

from .config import get_api_key


class ASRError(RuntimeError):
    pass


@dataclass
class Segment:
    start: float
    end: float
    text: str

    def to_line(self) -> str:
        return f"[{self.start:.2f}-{self.end:.2f}] {self.text}"


def _extract_wav(video_path: str) -> str:
    """用 ffmpeg 抽取 16k 单声道 wav，供本地 ASR 使用。"""
    fd, wav_path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", video_path,
           "-vn", "-ac", "1", "-ar", "16000", wav_path]
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=600)
    except FileNotFoundError as e:
        raise ASRError("未找到 ffmpeg，请先安装（Ubuntu: apt install ffmpeg / macOS: brew install ffmpeg）。") from e
    except subprocess.CalledProcessError as e:
        raise ASRError(f"音频抽取失败: {e.stderr.decode('utf-8', 'ignore')[:300]}") from e
    return wav_path


def _transcribe_faster_whisper(video_path: str, asr_cfg: Dict[str, Any]) -> List[Segment]:
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError as e:
        raise ASRError(
            "未安装 faster-whisper。执行 pip install 'douyin2muse[asr]'，"
            "或在 config.yaml 中把 asr.backend 改为 openai。"
        ) from e
    wav = _extract_wav(video_path)
    try:
        model = WhisperModel(asr_cfg.get("model", "small"), device="auto", compute_type="int8")
        segments, _info = model.transcribe(wav, language=asr_cfg.get("language") or None,
                                           vad_filter=True)
        return [Segment(round(s.start, 2), round(s.end, 2), s.text.strip())
                for s in segments if s.text.strip()]
    finally:
        os.unlink(wav)


def _transcribe_openai(video_path: str, asr_cfg: Dict[str, Any]) -> List[Segment]:
    api_key = get_api_key(asr_cfg)
    wav = _extract_wav(video_path)
    try:
        endpoint = asr_cfg.get("base_url", "https://api.openai.com/v1").rstrip("/") + "/audio/transcriptions"
        with open(wav, "rb") as f:
            resp = requests.post(
                endpoint,
                headers={"Authorization": f"Bearer {api_key}"},
                files={"file": ("audio.wav", f, "audio/wav")},
                data={"model": asr_cfg.get("model", "whisper-1"),
                      "response_format": "verbose_json",
                      "language": asr_cfg.get("language", "zh")},
                timeout=600,
            )
        if resp.status_code != 200:
            raise ASRError(f"ASR 接口返回 {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        segs = data.get("segments") or []
        if segs:
            return [Segment(round(s["start"], 2), round(s["end"], 2), s["text"].strip())
                    for s in segs if s.get("text", "").strip()]
        text = (data.get("text") or "").strip()
        return [Segment(0.0, 0.0, text)] if text else []
    finally:
        os.unlink(wav)


def transcribe(video_path: str, asr_cfg: Dict[str, Any]) -> List[Segment]:
    backend = asr_cfg.get("backend", "faster-whisper")
    if backend == "faster-whisper":
        return _transcribe_faster_whisper(video_path, asr_cfg)
    if backend == "openai":
        return _transcribe_openai(video_path, asr_cfg)
    if backend == "mock":
        from .mock_data import MOCK_SEGMENTS
        return list(MOCK_SEGMENTS)
    raise ASRError(f"未知的 asr.backend: {backend}（支持 faster-whisper / openai / mock）")


_TS_LINE = re.compile(r"^\[?(\d+(?:\.\d+)?)\s*[-–~]\s*(\d+(?:\.\d+)?)\]?\s*(.+)$")


def load_transcript_file(path: str, default_duration: Optional[float] = None) -> List[Segment]:
    """读取外部转写稿，跳过 ASR。

    支持两种格式：
    1. 带时间戳：``[0.00-5.20] 台词`` 或 ``0.00-5.20 台词``
    2. 纯文本：每行一句，按已知视频时长均分；未知时长则每句估 4 秒。
    """
    with open(path, "r", encoding="utf-8-sig") as f:
        lines = [ln.strip() for ln in f if ln.strip()]
    if not lines:
        raise ASRError(f"转写稿为空: {path}")
    segments: List[Segment] = []
    plain: List[str] = []
    for ln in lines:
        m = _TS_LINE.match(ln)
        if m:
            segments.append(Segment(float(m.group(1)), float(m.group(2)), m.group(3).strip()))
        else:
            plain.append(ln)
    if plain and not segments:
        step = (default_duration / len(plain)) if default_duration else 4.0
        segments = [Segment(round(i * step, 2), round((i + 1) * step, 2), t)
                    for i, t in enumerate(plain)]
    elif plain:
        raise ASRError("转写稿中时间戳行与纯文本行混用，请统一格式。")
    return segments

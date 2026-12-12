"""配置加载：内置默认值 + YAML 覆盖 + 环境变量读取 API Key。"""
from __future__ import annotations

import copy
import os
from typing import Any, Dict, Optional

import yaml

DEFAULTS: Dict[str, Any] = {
    "llm": {
        "base_url": "https://api.openai.com/v1",
        "api_key_env": "OPENAI_API_KEY",
        "model": "gpt-4o-mini",
        "vision": True,
        "temperature": 0.2,
        "timeout": 180,
    },
    "asr": {
        "backend": "faster-whisper",
        "model": "small",
        "language": "zh",
        "base_url": "https://api.openai.com/v1",
        "api_key_env": "OPENAI_API_KEY",
    },
    "parse": {
        "timeout": 15,
        "max_redirects": 5,
        "user_agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
        ),
    },
    "keyframes": {
        "max_frames": 12,
        "scene_threshold": 0.3,
    },
    "style": {
        "anime_style": "日式2D动漫风格，赛璐璐上色，干净线稿，柔和光影，电影感构图",
        "aspect_ratio": "9:16",
        "fps": 24,
        "negative_prompt": "写实, 真人, 3D渲染, 水印, 字幕, 文字, logo, 多余手指, 肢体畸形, 模糊, 低画质",
    },
    "image": {
        "enabled": False,
        "base_url": "https://api.openai.com/v1",
        "api_key_env": "OPENAI_API_KEY",
        "model": "gpt-image-1",
        "size": "1536x1024",
    },
}


class ConfigError(RuntimeError):
    pass


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """加载配置：显式路径 > 当前目录 config.yaml > 纯默认值。"""
    cfg = copy.deepcopy(DEFAULTS)
    candidate = path or ("config.yaml" if os.path.exists("config.yaml") else None)
    if candidate:
        if not os.path.exists(candidate):
            raise ConfigError(f"配置文件不存在: {candidate}")
        try:
            with open(candidate, "r", encoding="utf-8") as f:
                user_cfg = yaml.safe_load(f)
        except yaml.YAMLError as exc:
            raise ConfigError(f"配置文件的 YAML 语法有误，请检查缩进和标点：{candidate}") from exc
        if user_cfg is None:
            user_cfg = {}
        if not isinstance(user_cfg, dict):
            raise ConfigError(f"配置文件格式错误（应为 YAML 映射）: {candidate}")
        for section in DEFAULTS:
            if section in user_cfg and not isinstance(user_cfg[section], dict):
                raise ConfigError(f"配置节 {section} 应为 YAML 映射，请检查 {candidate}。")
        cfg = _deep_merge(cfg, user_cfg)
        for section, key in (("llm", "vision"), ("image", "enabled")):
            if not isinstance(cfg[section][key], bool):
                raise ConfigError(f"{section}.{key} 请填写 true 或 false，不要加引号。")
        if cfg["asr"]["backend"] == "openai" and "model" not in user_cfg.get("asr", {}):
            cfg["asr"]["model"] = "whisper-1"
    return cfg


def get_api_key(section: Dict[str, Any]) -> str:
    env_name = section.get("api_key_env", "OPENAI_API_KEY")
    key = os.environ.get(env_name, "").strip()
    if not key:
        raise ConfigError(
            f"环境变量 {env_name} 未设置。请先 export {env_name}=你的APIKey"
            "（或在 config.yaml 中把 api_key_env 指向你已设置的环境变量名）。"
        )
    return key

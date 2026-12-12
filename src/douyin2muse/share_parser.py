"""抖音分享链接解析。

链路：分享文案 → 提取链接 → 短链重定向溯源 → aweme_id → 分享页元数据 → 视频下载。

注意：抖音 Web 端风控与页面结构经常变动，本模块采用"尽力而为 + 明确报错"策略；
任何一步失败都会给出可操作的提示（例如改用 --local-video 传入已下载的视频）。
短链和分享页逐跳检查抖音域名，视频文件从页面提供的播放地址下载。
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from contextlib import closing
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urljoin, urlparse

import requests

ALLOWED_HOST_SUFFIXES = ("douyin.com", "iesdouyin.com")
URL_RE = re.compile(r"https?://[^\s\u4e00-\u9fff，、；;\"'<>（）()]+")
ID_PATTERNS = (
    re.compile(r"/video/(\d+)"),
    re.compile(r"/share/video/(\d+)"),
    re.compile(r"/note/(\d+)"),
    re.compile(r"/share/note/(\d+)"),
)


class ParseError(RuntimeError):
    pass


def _is_douyin_host(host: str) -> bool:
    host = (host or "").lower()
    return any(host == s or host.endswith("." + s) for s in ALLOWED_HOST_SUFFIXES)


def extract_url(text: str) -> Optional[str]:
    """从分享文案中提取第一个抖音链接（优先短链）。"""
    urls = [u.rstrip(".,;，。") for u in URL_RE.findall(text or "")]
    douyin_urls = [u for u in urls if _is_douyin_host(urlparse(u).hostname or "")]
    if not douyin_urls:
        return None
    short = [u for u in douyin_urls if (urlparse(u).hostname or "").lower() == "v.douyin.com"]
    return (short or douyin_urls)[0]


def extract_aweme_id(url: str) -> Optional[str]:
    """从标准视频页 / 分享页 URL 中提取作品 ID；保留全部数字位。"""
    for pat in ID_PATTERNS:
        m = pat.search(url)
        if m:
            return m.group(1)
    qs = parse_qs(urlparse(url).query)
    for key in ("modal_id", "aweme_id", "item_id"):
        if key in qs and qs[key] and qs[key][0].isdigit():
            return qs[key][0]
    return None


def resolve_short_url(url: str, timeout: int = 15, max_redirects: int = 5,
                      user_agent: str = "Mozilla/5.0") -> str:
    """跟随 3xx 重定向还原真实链接；只允许抖音域名，防止被带到站外。"""
    return _share_page(url, timeout, user_agent, max_redirects)[0]


def _share_page(url: str, timeout: int, user_agent: str, max_redirects: int = 5):
    with closing(requests.Session()) as session:
        for _ in range(max_redirects + 1):
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https") or not _is_douyin_host(parsed.hostname or ""):
                raise ParseError(f"重定向到了非抖音域名或不支持的协议，已停止: {parsed.hostname}")
            try:
                resp = session.get(url, allow_redirects=False, timeout=timeout,
                                   headers={"User-Agent": user_agent})
                resp.raise_for_status()
            except requests.RequestException as e:
                raise ParseError("获取抖音页面失败，可改用 --local-video 传入本地视频。") from e
            if resp.status_code not in (301, 302, 303, 307, 308):
                return url, resp.text
            loc = resp.headers.get("Location")
            if not loc:
                raise ParseError("重定向响应缺少 Location 头")
            url = urljoin(url, loc)
    raise ParseError(f"重定向次数超过上限({max_redirects})，疑似风控拦截")


def _find_item(obj: Any) -> Optional[Dict[str, Any]]:
    """在分享页 JSON 中递归查找作品对象（含 desc 与 video 字段的映射）。"""
    if isinstance(obj, dict):
        if "video" in obj and "desc" in obj:
            return obj
        for v in obj.values():
            found = _find_item(v)
            if found:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _find_item(v)
            if found:
                return found
    return None


def fetch_metadata(aweme_id: str, timeout: int = 15,
                   user_agent: str = "Mozilla/5.0") -> Dict[str, Any]:
    """从 iesdouyin 分享页解析作品元数据（标题/作者/时长/播放地址）。

    页面结构可能随抖音改版失效；失败时抛出 ParseError 并提示替代方案。
    """
    url = f"https://www.iesdouyin.com/share/video/{aweme_id}/"
    _, html = _share_page(url, timeout, user_agent)
    m = re.search(r"window\._ROUTER_DATA\s*=\s*(\{.*?\})\s*;?\s*</script>", html, re.DOTALL)
    if not m:
        raise ParseError(
            "分享页未包含 _ROUTER_DATA（可能触发风控或页面已改版）。"
            "可改用 --local-video 传入已下载的视频。"
        )
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError as e:
        raise ParseError(f"分享页数据解析失败: {e}") from e

    item = _find_item(data)
    if not item:
        raise ParseError("分享页数据中未找到作品信息（视频可能已删除或仅粉丝可见）。")

    video = item.get("video") or {}
    play_urls: List[str] = ((video.get("play_addr") or {}).get("url_list")) or []
    play_url = play_urls[0] if play_urls else ""
    duration_ms = video.get("duration") or 0
    return {
        "aweme_id": aweme_id,
        "title": item.get("desc") or "",
        "author": ((item.get("author") or {}).get("nickname")) or "",
        "duration": round(duration_ms / 1000.0, 2) if duration_ms else None,
        "play_url": play_url,
        "share_url": url,
    }


def download_video(play_url: str, dest: str, timeout: int = 60,
                   user_agent: str = "Mozilla/5.0") -> str:
    """流式下载视频到本地。"""
    if not play_url:
        raise ParseError("元数据中没有可用的播放地址。可改用 --local-video 传入已下载的视频。")
    directory = os.path.dirname(os.path.abspath(dest))
    temporary = None
    try:
        with requests.get(play_url, stream=True, timeout=timeout,
                          headers={"User-Agent": user_agent,
                                   "Referer": "https://www.douyin.com/"}) as resp:
            resp.raise_for_status()
            if resp.headers.get("Content-Type", "").lower().startswith(("text/", "application/json")):
                raise ParseError("播放地址未返回视频，可改用 --local-video 传入本地视频。")
            os.makedirs(directory, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=directory, suffix=".part", delete=False) as f:
                temporary = f.name
                for chunk in resp.iter_content(chunk_size=1 << 16):
                    if chunk:
                        f.write(chunk)
        if os.path.getsize(temporary) < 1024:
            raise ParseError("下载到的文件过小，可改用 --local-video 传入本地视频。")
        os.replace(temporary, dest)
        temporary = None
    except requests.RequestException as e:
        raise ParseError("视频下载失败，可改用 --local-video 传入本地视频。") from e
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)
    return dest


def resolve_source(text: str, parse_cfg: Dict[str, Any]) -> Dict[str, Any]:
    """分享文案/链接 → {share_url, aweme_id, final_url, ...metadata}。"""
    url = extract_url(text)
    if not url:
        raise ParseError("未在输入中找到抖音链接（支持 v.douyin.com 短链或 www.douyin.com/video/... 链接）。")
    kw = {"timeout": parse_cfg.get("timeout", 15), "user_agent": parse_cfg.get("user_agent", "Mozilla/5.0")}
    final_url = url
    aweme_id = extract_aweme_id(url)
    if not aweme_id:
        final_url = resolve_short_url(url, max_redirects=parse_cfg.get("max_redirects", 5), **kw)
        aweme_id = extract_aweme_id(final_url)
    if not aweme_id:
        raise ParseError(f"无法从链接中解析出作品 ID: {final_url}（可能是直播/主页/活动页而非视频）。")
    meta = fetch_metadata(aweme_id, **kw)
    meta.update({"share_url_input": url, "final_url": final_url})
    return meta

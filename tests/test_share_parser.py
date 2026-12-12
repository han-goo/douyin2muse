"""分享链接解析单元测试（全部离线，HTTP 用 mock）。"""
import json
from unittest.mock import MagicMock, patch

import pytest

from douyin2muse.share_parser import (
    ParseError,
    extract_aweme_id,
    extract_url,
    resolve_short_url,
    resolve_source,
)

SHARE_TEXT = (
    "7.43 复制打开抖音，看看【某作者的作品】雨夜的故事 "
    "https://v.douyin.com/iAbCdEfG/ 复制此链接，打开Dou音搜索"
)


def test_extract_url_from_share_text():
    assert extract_url(SHARE_TEXT) == "https://v.douyin.com/iAbCdEfG/"


def test_extract_url_prefers_short_link():
    text = "https://www.douyin.com/video/123 和 https://v.douyin.com/abc/"
    assert extract_url(text) == "https://v.douyin.com/abc/"


def test_extract_url_ignores_non_douyin():
    assert extract_url("看看 https://example.com/video/123 这个") is None
    assert extract_url("没有链接的文案") is None


def test_extract_aweme_id_variants():
    assert extract_aweme_id("https://www.douyin.com/video/7412530983091234567") == "7412530983091234567"
    assert extract_aweme_id("https://www.iesdouyin.com/share/video/7412530983091234567/?x=1") == "7412530983091234567"
    assert extract_aweme_id("https://www.douyin.com/discover?modal_id=7412530983091234567") == "7412530983091234567"
    assert extract_aweme_id("https://v.douyin.com/iAbCdEfG/") is None


def _redirect(location):
    resp = MagicMock()
    resp.status_code = 302
    resp.headers = {"Location": location}
    return resp


def _ok():
    resp = MagicMock()
    resp.status_code = 200
    resp.headers = {}
    return resp


@patch("douyin2muse.share_parser.requests.Session")
def test_resolve_short_url_follows_redirects(mock_session):
    mock_session.return_value.get.side_effect = [
        _redirect("https://www.iesdouyin.com/share/video/7412530983091234567/?region=CN"),
        _ok(),
    ]
    final = resolve_short_url("https://v.douyin.com/iAbCdEfG/")
    assert "7412530983091234567" in final


@patch("douyin2muse.share_parser.requests.Session")
def test_resolve_short_url_rejects_external_host(mock_session):
    mock_session.return_value.get.side_effect = [_redirect("https://evil.example.com/phish")]
    with pytest.raises(ParseError, match="非抖音域名"):
        resolve_short_url("https://v.douyin.com/iAbCdEfG/")


@patch("douyin2muse.share_parser.fetch_metadata")
@patch("douyin2muse.share_parser.resolve_short_url")
def test_resolve_source_end_to_end(mock_resolve, mock_meta):
    mock_resolve.return_value = "https://www.iesdouyin.com/share/video/7412530983091234567/"
    mock_meta.return_value = {"aweme_id": "7412530983091234567", "title": "t", "play_url": "u"}
    info = resolve_source(SHARE_TEXT, {"timeout": 5, "max_redirects": 3, "user_agent": "ua"})
    assert info["aweme_id"] == "7412530983091234567"
    assert info["share_url_input"] == "https://v.douyin.com/iAbCdEfG/"


def test_resolve_source_no_link():
    with pytest.raises(ParseError, match="未在输入中找到抖音链接"):
        resolve_source("纯文案没有链接", {})


@patch("douyin2muse.share_parser.requests.Session")
def test_relative_redirect_and_public_metadata(session):
    data = {"item": {"desc": "样例", "author": {"nickname": "示例作者"},
                     "video": {"duration": 12345, "play_addr": {
                         "url_list": ["https://www.douyin.com/playwm/abc/"]}}}}
    page = _ok()
    page.text = f"<script>window._ROUTER_DATA = {json.dumps(data)}; </script>"
    request = session.return_value.get
    request.side_effect = [_redirect("/video/123"), _ok(), page]
    result = resolve_source(SHARE_TEXT, {})
    assert result["final_url"] == "https://v.douyin.com/video/123"
    assert result["duration"] == 12.35
    assert result["author"] == "示例作者"
    assert result["play_url"] == "https://www.douyin.com/playwm/abc/"
    assert all(not call.kwargs["allow_redirects"] for call in request.call_args_list)


@patch("douyin2muse.share_parser.requests.Session")
def test_share_page_rejects_external_redirect(session):
    session.return_value.get.side_effect = [_redirect("//other.example/video/123")]
    with pytest.raises(ParseError, match="非抖音域名"):
        resolve_source("https://www.douyin.com/video/123", {})
    session.return_value.get.assert_called_once()

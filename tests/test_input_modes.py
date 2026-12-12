"""不用真实网络、模型或抖音账号的回归测试。"""
import json
import shutil
import subprocess
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from douyin2muse import keyframes
from douyin2muse.cli import main
from douyin2muse.config import ConfigError, DEFAULTS, load_config
from douyin2muse.mock_data import MOCK_STORYBOARD
from douyin2muse.pipeline import run
from douyin2muse.share_parser import ParseError, download_video


def fake_frame(video_path, t, dest):
    Path(dest).write_bytes(b"sample")
    return True


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("测试期间不应访问网络")
    monkeypatch.setattr("requests.sessions.Session.request", unexpected)


def test_mock_never_generates_images(tmp_path):
    cfg = deepcopy(DEFAULTS)
    cfg["image"]["enabled"] = True
    with patch("douyin2muse.pipeline.generate_sheets") as generate:
        result = run(mock=True, gen_sheets=True, cfg=cfg, output=str(tmp_path))
    generate.assert_not_called()
    assert len(result["files"]) == 6
    assert "三视图" in (tmp_path / "characters.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("count", ["0", "-1"])
def test_cli_rejects_invalid_frame_limit_before_work(count, tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["--mock", "--max-frames", count]) == 1
    assert "正整数" in capsys.readouterr().err
    assert not (tmp_path / "output").exists()


@pytest.mark.parametrize("count", [0, -1, True, 1.5, "2"])
def test_direct_invalid_frame_limit(count, tmp_path):
    with pytest.raises(keyframes.FrameError, match="正整数"):
        keyframes.extract_keyframes("demo.mp4", str(tmp_path), count)


def test_only_first_frame_needs_no_scene_scan(tmp_path):
    with patch.object(keyframes, "_grab_frame", side_effect=fake_frame) as grab, \
            patch.object(subprocess, "run") as execute:
        frames = keyframes.extract_keyframes("demo.mp4", str(tmp_path), 1)
    execute.assert_not_called()
    grab.assert_called_once()
    assert frames == [(0.0, str(tmp_path / "first.jpg"))]


def test_duplicate_scene_timestamps_and_limit(tmp_path):
    result = Mock(stderr=b"pts_time:0 pts_time:0.0001 pts_time:2 pts_time:3 pts_time:4")
    with patch.object(keyframes, "_grab_frame", side_effect=fake_frame) as grab, \
            patch.object(subprocess, "run", return_value=result):
        frames = keyframes.extract_keyframes("demo.mp4", str(tmp_path), 3)
    assert [t for t, _ in frames] == [0.0, 3.0, 4.0]
    assert grab.call_count == 3


def test_no_stale_frame_reuse(tmp_path):
    previous = tmp_path / "first.jpg"
    previous.write_bytes(b"old")
    with patch.object(subprocess, "run"):
        assert keyframes.extract_keyframes("demo.mp4", str(tmp_path), 1) == []
    assert previous.read_bytes() == b"old"


@pytest.mark.parametrize("local_video", [False, True])
def test_transcript_without_vision_marks_all_shots(local_video, tmp_path):
    transcript = tmp_path / "台词.txt"
    transcript.write_text("[0-5] 你好！", encoding="utf-8-sig")
    video = tmp_path / "片段.mp4"
    video.touch()
    cfg = deepcopy(DEFAULTS)
    cfg["llm"]["vision"] = not local_video
    with patch("douyin2muse.pipeline.extract_keyframes") as extract, \
            patch("douyin2muse.pipeline.transcribe") as transcribe, \
            patch("douyin2muse.storyboard.chat", return_value=json.dumps(MOCK_STORYBOARD)) as chat:
        result = run(local_video=str(video) if local_video else None, from_transcript=str(transcript),
                     cfg=cfg, output=str(tmp_path))
    extract.assert_not_called()
    transcribe.assert_not_called()
    prompt = chat.call_args.args[0][1]["content"]
    assert "[0.00-5.00] 你好！" in prompt
    assert "uncertain=true" in prompt
    assert len(result["uncertain_shots"]) == result["shots"]
    source = "本地视频" if local_video else "外部转写稿"
    assert source in (tmp_path / "storyboard.md").read_text(encoding="utf-8")


def test_no_text_or_frames_does_not_call_model(tmp_path):
    video = tmp_path / "无声.mp4"
    video.touch()
    cfg = deepcopy(DEFAULTS)
    cfg["llm"]["vision"] = False
    with patch("douyin2muse.pipeline.transcribe", return_value=[]), \
            patch("douyin2muse.storyboard.chat") as chat, pytest.raises(ValueError, match="没有可用"):
        run(local_video=str(video), cfg=cfg, output=str(tmp_path))
    chat.assert_not_called()


def test_invalid_config_and_backend_default(tmp_path):
    path = tmp_path / "config.yaml"
    for text in ("keyframes: [", "keyframes: null", 'image: {enabled: "false"}'):
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ConfigError):
            load_config(str(path))
    path.write_text("asr: {backend: openai}", encoding="utf-8")
    assert load_config(str(path))["asr"]["model"] == "whisper-1"


@pytest.mark.parametrize("kind, content", [
    ("text/html", b"unavailable" * 512),
    ("video/mp4", b"too small"),
    ("video/mp4", b"x" * 2048),
])
def test_only_replace_download_on_success(kind, content, tmp_path):
    target = tmp_path / "source.mp4"
    target.write_bytes(b"previous")
    with patch("douyin2muse.share_parser.requests.get") as get:
        response = get.return_value.__enter__.return_value
        response.headers = {"Content-Type": kind}
        response.iter_content.return_value = [content]
        if kind == "video/mp4" and len(content) >= 1024:
            download_video("https://www.douyin.com/test", str(target))
            assert target.read_bytes() == content
        else:
            with pytest.raises(ParseError):
                download_video("https://www.douyin.com/test", str(target))
            assert target.read_bytes() == b"previous"
    assert not list(tmp_path.glob("*.part"))


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="需要 FFmpeg")
def test_local_video_with_real_ffmpeg_and_mock_model(tmp_path):
    video = tmp_path / "本地素材.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "color=c=blue:s=160x120:r=10:d=3", "-c:v", "mpeg4", str(video)],
                   check=True, timeout=30)
    transcript = tmp_path / "转写.txt"
    transcript.write_text("[0-3] 你好", encoding="utf-8")
    with patch("douyin2muse.storyboard.chat", return_value=json.dumps(MOCK_STORYBOARD)) as chat:
        run(local_video=str(video), from_transcript=str(transcript),
            cfg=deepcopy(DEFAULTS), output=str(tmp_path / "out"))
    prompt = chat.call_args.args[0][1]["content"]
    assert len([part for part in prompt if part["type"] == "image_url"]) == 3
    files = sorted((tmp_path / "out" / "keyframes").glob("*.jpg"))
    assert len(files) == 3
    assert all(path.read_bytes().startswith(b"\xff\xd8") for path in files)

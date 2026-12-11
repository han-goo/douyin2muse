"""渲染与离线全链路测试。"""
import json
import os

from douyin2muse.characters import ensure_character_locks
from douyin2muse.mock_data import MOCK_STORYBOARD
from douyin2muse.pipeline import run
from douyin2muse.render import render_characters_md, render_muse_prompt, render_storyboard_md
from douyin2muse.schema import storyboard_from_dict


def _sb():
    sb = storyboard_from_dict(MOCK_STORYBOARD)
    ensure_character_locks(sb)
    return sb


def test_muse_prompt_contains_all_shots_and_locks():
    sb = _sb()
    text = render_muse_prompt(sb)
    for shot in sb.shots:
        assert shot.id in text
        assert shot.visual_prompt in text
    for ch in sb.characters:
        assert ch.id in text
        assert ch.three_view_prompt in text
    assert "三视图" in text
    assert "一致性校验清单" in text
    assert "负面提示词" in text


def test_characters_md_has_three_view_prompts():
    text = render_characters_md(_sb())
    assert "正面" in text and "侧面" in text and "背面" in text
    assert "先定模，后分镜" in text


def test_storyboard_md_readable():
    text = render_storyboard_md(_sb())
    assert "分镜表" in text and "剧情梗概" in text
    assert "拿着，别淋着。" in text


def test_mock_pipeline_end_to_end(tmp_path):
    result = run(mock=True, output=str(tmp_path / "out"))
    assert result["shots"] == 5
    assert result["characters"] == 2
    assert result["total_duration"] == 32.0
    for name in ("storyboard.json", "storyboard.md", "characters.md",
                 "muse_prompt.md", "meta.json", "transcript.txt"):
        assert os.path.exists(os.path.join(result["output_dir"], name)), name
    with open(os.path.join(result["output_dir"], "storyboard.json"), encoding="utf-8") as f:
        data = json.load(f)
    assert data["total_duration"] == 32.0
    assert len(data["shots"]) == 5
    # 三视图提示词已自动补全
    for c in data["characters"]:
        assert "三视图" in c["three_view_prompt"]
        assert c["lock_notes"]

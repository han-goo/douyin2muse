"""数据结构与校验测试。"""
import copy

from douyin2muse.mock_data import MOCK_STORYBOARD
from douyin2muse.schema import storyboard_from_dict, validate_storyboard


def _sb():
    return storyboard_from_dict(copy.deepcopy(MOCK_STORYBOARD))


def test_mock_storyboard_valid():
    assert validate_storyboard(_sb()) == []


def test_roundtrip_dict():
    sb = _sb()
    d = sb.to_dict()
    sb2 = storyboard_from_dict(d)
    assert validate_storyboard(sb2) == []
    assert [s.id for s in sb.shots] == [s.id for s in sb2.shots]
    assert d["total_duration"] == 32.0


def test_bad_character_reference_detected():
    data = copy.deepcopy(MOCK_STORYBOARD)
    data["shots"][0]["character_ids"] = ["C99"]
    errors = validate_storyboard(storyboard_from_dict(data))
    assert any("不存在的角色 C99" in e for e in errors)


def test_bad_scene_reference_detected():
    data = copy.deepcopy(MOCK_STORYBOARD)
    data["shots"][0]["scene_id"] = "SC99"
    errors = validate_storyboard(storyboard_from_dict(data))
    assert any("不存在的场景 SC99" in e for e in errors)


def test_overlapping_shots_detected():
    data = copy.deepcopy(MOCK_STORYBOARD)
    data["shots"][1]["start"] = 3.0  # 与 S01 (0-5) 重叠
    errors = validate_storyboard(storyboard_from_dict(data))
    assert any("时间重叠" in e for e in errors)


def test_invalid_time_range_detected():
    data = copy.deepcopy(MOCK_STORYBOARD)
    data["shots"][0]["end"] = 0.0
    errors = validate_storyboard(storyboard_from_dict(data))
    assert any("必须大于" in e for e in errors)


def test_narrator_dialogue_allowed():
    sb = _sb()
    assert any(d.character_id == "旁白" for s in sb.shots for d in s.dialogue)
    assert validate_storyboard(sb) == []

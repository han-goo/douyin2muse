"""分镜脚本数据结构与校验。

本模块定义项目唯一的数据契约：
- ``storyboard.json`` 供程序 / Agent 消费；
- ``muse_prompt.md`` 由同一份数据渲染，供 Muse 等视频生成 Agent 消费。

设计原则（高确定性）：
1. 每个镜头有唯一 ID、精确起止时间、景别、运镜、角色引用、画面提示词；
2. 角色有稳定 ID 与外观锁定描述，所有镜头通过 ID 引用，杜绝人物走偏；
3. 无法从素材确认的细节必须显式标注 ``uncertain=True``，而不是让模型编造。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

NARRATOR = "旁白"  # 旁白/画外音的固定说话人 ID


@dataclass
class Dialogue:
    character_id: str  # 角色 ID（如 C1）；旁白用 "旁白"
    line: str
    emotion: str = "平静"


@dataclass
class Shot:
    id: str  # S01, S02, ...
    scene_id: str  # 引用 Scene.id
    start: float  # 秒
    end: float  # 秒
    shot_size: str  # 远景/全景/中景/近景/特写
    camera: str  # 固定/推/拉/摇/移/跟 ...
    character_ids: List[str]  # 出镜角色 ID 列表
    action: str  # 画面动作与事件（忠实原片）
    visual_prompt: str  # 动漫风格画面生成提示词（自包含，引用角色定模）
    dialogue: List[Dialogue] = field(default_factory=list)
    audio: str = ""  # 音效 / 环境声 / BGM 提示
    transition: str = "cut"  # 到下一镜头的转场: cut/dissolve/fade ...
    uncertain: bool = False  # 画面细节无法从素材确认时为 True

    @property
    def duration(self) -> float:
        return round(self.end - self.start, 2)


@dataclass
class Character:
    id: str  # C1, C2, ...
    name: str
    role: str  # 主角/配角/群像
    appearance: str  # 外观锁定：发型发色/瞳色/服装/配饰/体型/年龄段
    personality: str = ""
    voice: str = ""  # 声线描述，供配音参考
    three_view_prompt: str = ""  # 三视图定模生成提示词
    lock_notes: str = ""  # 一致性锁定规则


@dataclass
class Scene:
    id: str  # SC1, SC2, ...
    location: str
    time_of_day: str
    mood: str
    description: str


@dataclass
class StyleGuide:
    style: str
    palette: str = ""
    aspect_ratio: str = "9:16"
    fps: int = 24
    negative_prompt: str = ""


@dataclass
class Storyboard:
    meta: Dict[str, Any]
    synopsis: str
    style_guide: StyleGuide
    characters: List[Character]
    scenes: List[Scene]
    shots: List[Shot]

    @property
    def total_duration(self) -> float:
        return round(max((s.end for s in self.shots), default=0.0), 2)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        for shot, raw in zip(self.shots, d["shots"]):
            raw["duration"] = shot.duration
        d["total_duration"] = self.total_duration
        return d


def _req(d: Dict[str, Any], key: str, default: Any = None) -> Any:
    v = d.get(key, default)
    return default if v is None else v


def storyboard_from_dict(data: Dict[str, Any], meta: Dict[str, Any] | None = None,
                         style_guide: StyleGuide | None = None) -> Storyboard:
    """从 LLM 输出 / JSON 文件宽容地构建 Storyboard（缺失可选字段用默认值）。"""
    characters = [
        Character(
            id=str(c["id"]), name=str(_req(c, "name", "")),
            role=str(_req(c, "role", "配角")),
            appearance=str(_req(c, "appearance", "")),
            personality=str(_req(c, "personality", "")),
            voice=str(_req(c, "voice", "")),
            three_view_prompt=str(_req(c, "three_view_prompt", "")),
            lock_notes=str(_req(c, "lock_notes", "")),
        )
        for c in _req(data, "characters", [])
    ]
    scenes = [
        Scene(
            id=str(s["id"]), location=str(_req(s, "location", "")),
            time_of_day=str(_req(s, "time_of_day", "")),
            mood=str(_req(s, "mood", "")),
            description=str(_req(s, "description", "")),
        )
        for s in _req(data, "scenes", [])
    ]
    shots = []
    for s in _req(data, "shots", []):
        shots.append(Shot(
            id=str(s["id"]), scene_id=str(_req(s, "scene_id", scenes[0].id if scenes else "SC1")),
            start=float(s["start"]), end=float(s["end"]),
            shot_size=str(_req(s, "shot_size", "中景")),
            camera=str(_req(s, "camera", "固定")),
            character_ids=[str(x) for x in _req(s, "character_ids", [])],
            action=str(_req(s, "action", "")),
            visual_prompt=str(_req(s, "visual_prompt", "")),
            dialogue=[
                Dialogue(character_id=str(_req(d, "character_id", NARRATOR)),
                         line=str(_req(d, "line", "")),
                         emotion=str(_req(d, "emotion", "平静")))
                for d in _req(s, "dialogue", [])
            ],
            audio=str(_req(s, "audio", "")),
            transition=str(_req(s, "transition", "cut")),
            uncertain=bool(_req(s, "uncertain", False)),
        ))
    shots.sort(key=lambda x: x.start)
    sg = style_guide or StyleGuide(style="日式2D动漫风格")
    return Storyboard(
        meta=meta or _req(data, "meta", {}),
        synopsis=str(_req(data, "synopsis", "")),
        style_guide=sg, characters=characters, scenes=scenes, shots=shots,
    )


def validate_storyboard(sb: Storyboard) -> List[str]:
    """返回错误列表；为空即通过。校验引用完整性与时间轴合法性。"""
    errors: List[str] = []
    char_ids = {c.id for c in sb.characters}
    scene_ids = {s.id for s in sb.scenes}

    for label, ids in (("镜头", [s.id for s in sb.shots]),
                       ("角色", [c.id for c in sb.characters]),
                       ("场景", [s.id for s in sb.scenes])):
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            errors.append(f"{label} ID 重复: {sorted(dup)}")

    if not sb.shots:
        errors.append("分镜为空：至少需要 1 个镜头")
    if not sb.scenes:
        errors.append("场景为空：至少需要 1 个场景")

    prev_end = None
    for shot in sb.shots:
        if shot.end <= shot.start:
            errors.append(f"{shot.id}: end({shot.end}) 必须大于 start({shot.start})")
        if prev_end is not None and shot.start < prev_end - 0.05:
            errors.append(f"{shot.id}: 与上一镜头时间重叠 (start={shot.start} < 上一镜头 end={prev_end})")
        prev_end = shot.end
        if shot.scene_id not in scene_ids:
            errors.append(f"{shot.id}: 引用了不存在的场景 {shot.scene_id}")
        for cid in shot.character_ids:
            if cid not in char_ids:
                errors.append(f"{shot.id}: 引用了不存在的角色 {cid}")
        for d in shot.dialogue:
            if d.character_id != NARRATOR and d.character_id not in char_ids:
                errors.append(f"{shot.id}: 台词引用了不存在的角色 {d.character_id}")
            if not d.line.strip():
                errors.append(f"{shot.id}: 存在空台词")
        if not shot.action.strip():
            errors.append(f"{shot.id}: action 不能为空")
        if not shot.visual_prompt.strip():
            errors.append(f"{shot.id}: visual_prompt 不能为空")

    for c in sb.characters:
        if not c.appearance.strip():
            errors.append(f"角色 {c.id}({c.name}): appearance 外观锁定描述不能为空")
    return errors

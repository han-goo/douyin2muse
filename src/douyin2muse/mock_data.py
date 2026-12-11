"""离线演示数据：原创微型故事《雨夜送伞》（约 32 秒，2 角色 / 2 场景 / 5 镜头）。

用于 --mock 全链路演示与单元测试，不含任何真实抖音内容。
"""
from __future__ import annotations

from .transcribe import Segment

MOCK_META = {
    "source": "mock",
    "title": "雨夜送伞（原创演示故事）",
    "author": "douyin2muse",
    "duration": 32.0,
    "aweme_id": None,
    "share_url_input": None,
}

MOCK_SEGMENTS = [
    Segment(5.0, 10.5, "拿着，别淋着。"),
    Segment(11.0, 17.5, "爷爷，那您怎么办？"),
    Segment(18.0, 25.5, "我家就在前面，跑两步就到。"),
    Segment(26.0, 31.5, "那把伞，我一直留着。"),
]

MOCK_STORYBOARD = {
    "synopsis": "雨夜的老街上，陈爷爷把唯一的伞让给了躲雨的少女林小满，自己冒雨小跑回家；那把伞成了小满珍藏多年的温暖记忆。",
    "characters": [
        {
            "id": "C1", "name": "林小满", "role": "主角",
            "appearance": "16岁少女，黑色齐肩短发微内扣，琥珀色圆眼，米色针织开衫内搭白色连衣裙，红色帆布鞋，背棕色小书包，身形纤细",
            "personality": "懂事、腼腆、心怀感恩",
            "voice": "清亮少女音，语速偏慢",
        },
        {
            "id": "C2", "name": "陈爷爷", "role": "配角",
            "appearance": "70岁老人，灰白短发，圆框眼镜，深蓝色旧夹克配灰色长裤，黑色布鞋，右手拄木拐杖，身形清瘦微驼背",
            "personality": "慈祥、爽利、乐于照顾晚辈",
            "voice": "温厚老年男声，略带沙哑",
        },
    ],
    "scenes": [
        {
            "id": "SC1", "location": "老街店铺屋檐下", "time_of_day": "夜晚",
            "mood": "湿冷中带着暖意",
            "description": "雨夜老街，暖黄路灯映着湿漉漉的青石板，店铺屋檐滴水，远处霓虹虚化",
        },
        {
            "id": "SC2", "location": "老街石板路", "time_of_day": "夜晚",
            "mood": "温情、怅然",
            "description": "雨幕中的石板路向远处延伸，暖黄路灯串成光点，路尽头是低矮民居",
        },
    ],
    "shots": [
        {
            "id": "S01", "scene_id": "SC1", "start": 0.0, "end": 5.0,
            "shot_size": "全景", "camera": "固定", "character_ids": ["C1"],
            "action": "雨夜老街，林小满抱着书包躲在店铺屋檐下，望着密集的雨帘发愁",
            "visual_prompt": "日式2D动漫风格，雨夜老街全景，固定镜头：暖黄路灯下的青石板路泛着水光，16岁少女C1（黑色齐肩短发、米色开衫白裙、棕色书包）抱包站在屋檐下望向雨幕，檐口滴水成线，远处霓虹虚化，赛璐璐上色，柔和光影",
            "dialogue": [], "audio": "密集雨声，远处隐约车流", "transition": "cut", "uncertain": False,
        },
        {
            "id": "S02", "scene_id": "SC1", "start": 5.0, "end": 11.0,
            "shot_size": "中景", "camera": "推", "character_ids": ["C1", "C2"],
            "action": "陈爷爷拄拐从画面右侧走近，把一把长柄伞递到小满面前",
            "visual_prompt": "日式2D动漫风格，雨夜屋檐下中景缓推：70岁老人C2（灰白短发、圆框眼镜、深蓝旧夹克、木拐杖）微笑将长柄伞递向少女C1（黑色齐肩短发、米色开衫白裙），暖黄路灯光勾勒两人轮廓，雨丝在灯光中发亮",
            "dialogue": [{"character_id": "C2", "line": "拿着，别淋着。", "emotion": "慈祥"}],
            "audio": "雨声，拐杖点地声", "transition": "cut", "uncertain": False,
        },
        {
            "id": "S03", "scene_id": "SC1", "start": 11.0, "end": 18.0,
            "shot_size": "近景", "camera": "固定", "character_ids": ["C1"],
            "action": "小满惊讶地抬头，双手轻推伞柄想要婉拒",
            "visual_prompt": "日式2D动漫风格，近景固定镜头：少女C1（黑色齐肩短发、琥珀色圆眼、米色开衫白裙）惊讶抬头，双手轻推面前的长柄伞柄，眼神犹豫而感激，背景雨幕与暖黄灯光虚化",
            "dialogue": [{"character_id": "C1", "line": "爷爷，那您怎么办？", "emotion": "惊讶、关切"}],
            "audio": "雨声渐弱，突出人声", "transition": "cut", "uncertain": False,
        },
        {
            "id": "S04", "scene_id": "SC2", "start": 18.0, "end": 26.0,
            "shot_size": "中景", "camera": "跟", "character_ids": ["C2"],
            "action": "陈爷爷笑着摆摆手，抬拐杖指向街道前方，示意自己家很近",
            "visual_prompt": "日式2D动漫风格，雨夜石板路中景跟拍：老人C2（灰白短发、圆框眼镜、深蓝旧夹克）笑着摆手，抬木拐杖指向街道尽头的低矮民居，暖黄路灯串成光点，雨丝斜织",
            "dialogue": [{"character_id": "C2", "line": "我家就在前面，跑两步就到。", "emotion": "爽朗、安抚"}],
            "audio": "雨声，轻快温暖的钢琴BGM渐入", "transition": "dissolve", "uncertain": False,
        },
        {
            "id": "S05", "scene_id": "SC2", "start": 26.0, "end": 32.0,
            "shot_size": "远景", "camera": "拉", "character_ids": ["C1", "C2"],
            "action": "小满撑着伞站在原地，目送爷爷小跑着穿过雨幕远去，镜头缓缓拉远",
            "visual_prompt": "日式2D动漫风格，雨夜老街远景缓慢拉镜头：少女C1（黑色齐肩短发、米色开衫白裙）撑长柄伞立于暖黄路灯下，远处老人C2（深蓝旧夹克、木拐杖）小跑穿过雨幕，石板路水光倒映灯影，画面温柔怅然",
            "dialogue": [{"character_id": "旁白", "line": "那把伞，我一直留着。", "emotion": "怀念、温柔"}],
            "audio": "雨声与钢琴BGM收尾，渐弱", "transition": "fade", "uncertain": False,
        },
    ],
}

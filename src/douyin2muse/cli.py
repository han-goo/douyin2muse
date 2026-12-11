"""命令行入口。"""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from . import __version__
from .config import ConfigError, load_config
from .llm import LLMError
from .pipeline import run
from .share_parser import ParseError
from .transcribe import ASRError


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="douyin2muse",
        description="解析抖音分享链接 → 完整分镜脚本 + 角色三视图定模 → Muse 动漫风格复刻指令包",
        epilog=(
            "示例:\n"
            "  douyin2muse --mock -o examples/sample_output\n"
            "  douyin2muse \"7.43 复制打开抖音… https://v.douyin.com/xxxx/ …\" -o out\n"
            "  douyin2muse --local-video demo.mp4 -o out\n"
            "  douyin2muse --local-video demo.mp4 --from-transcript transcript.txt -o out\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("source", nargs="?", help="抖音分享文案或链接（支持短链）")
    p.add_argument("--local-video", metavar="PATH", help="使用本地视频文件（解析失败时的兜底方案）")
    p.add_argument("--from-transcript", metavar="PATH", help="使用外部转写稿，跳过 ASR")
    p.add_argument("--mock", action="store_true", help="离线演示模式（原创示例故事，不访问网络）")
    p.add_argument("-o", "--output", default="output", help="输出目录（默认 ./output）")
    p.add_argument("--config", metavar="PATH", help="配置文件路径（默认读取当前目录 config.yaml）")
    p.add_argument("--style", metavar="TEXT", help="覆盖动漫风格描述")
    p.add_argument("--ratio", metavar="R", help="覆盖画幅比例，如 9:16 / 16:9")
    p.add_argument("--no-vision", action="store_true", help="不使用关键帧视觉理解，仅凭转写生成分镜")
    p.add_argument("--gen-sheets", action="store_true", help="调用图像接口生成角色三视图定模图（需 image.enabled=true）")
    p.add_argument("--max-frames", type=int, metavar="N", help="关键帧数量上限")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cfg = load_config(args.config)
        if args.style:
            cfg["style"]["anime_style"] = args.style
        if args.ratio:
            cfg["style"]["aspect_ratio"] = args.ratio
        if args.no_vision:
            cfg["llm"]["vision"] = False
        if args.max_frames:
            cfg["keyframes"]["max_frames"] = args.max_frames
        result = run(source=args.source, local_video=args.local_video, mock=args.mock,
                     output=args.output, cfg=cfg, from_transcript=args.from_transcript,
                     gen_sheets=args.gen_sheets)
        print("\n===== 结果摘要 =====")
        print(f"输出目录: {result['output_dir']}")
        print(f"镜头 {result['shots']} 个 ｜ 角色 {result['characters']} 个 ｜ 场景 {result['scenes']} 个 ｜ 总时长 {result['total_duration']}s")
        if result["uncertain_shots"]:
            print(f"画面细节待确认镜头: {', '.join(result['uncertain_shots'])}")
        print("下一步: 把 muse_prompt.md 整体交给 Muse，先按第 2 节生成三视图定模，再逐镜头生成。")
        return 0
    except (ParseError, ASRError, LLMError, ConfigError) as e:
        print(f"\n❌ {e}", file=sys.stderr)
        return 1
    except (FileNotFoundError, ValueError, RuntimeError) as e:
        print(f"\n❌ {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n已取消", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())

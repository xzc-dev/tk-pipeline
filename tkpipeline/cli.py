"""命令行入口：python -m tkpipeline doctor / run / dedup

刻意不引入 click、typer 这类依赖——面试环境里 `py -3 -m tkpipeline run --dry-run`
就能跑，不需要先装一堆包。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import dedup as dedup_stage
from . import pipeline
from .config import Config


def _resolve_root(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).resolve()
    return Path.cwd()


def cmd_doctor(args) -> int:
    cfg = Config.load(_resolve_root(args.root) / "config.toml")
    rows = pipeline.doctor(cfg)
    width = max(len(name) for name, _, _ in rows)
    ok_all = True
    for name, ok, detail in rows:
        mark = "OK  " if ok else "FAIL"
        ok_all = ok_all and ok
        print(f"[{mark}] {name.ljust(width)}  {detail}")
    return 0 if ok_all else 1


def cmd_run(args) -> int:
    cfg = Config.load(_resolve_root(args.root) / "config.toml")
    report = pipeline.run(cfg, dry_run=args.dry_run, skip_publish=args.skip_publish)
    print(json.dumps(report["stages"], ensure_ascii=False, indent=2))
    print(f"\nmanifest -> {report['manifest']}  ({report['elapsed_sec']}s)")
    return 0


def cmd_dedup(args) -> int:
    cfg = Config.load(_resolve_root(args.root) / "config.toml")
    from . import collect as collect_stage

    candidates = collect_stage.collect(cfg, dry_run=False)
    if not candidates:
        print("投递箱里没有素材，先放几个 mp4 到", cfg.path("paths.input_dir"))
        return 1
    results = dedup_stage.process(cfg, candidates, dry_run=args.dry_run)
    for row in results:
        print(f"- {row['source_id']}: {row['status']}")
        if row.get("command"):
            print(f"  {row['command']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tkpipeline", description="TikTok 短视频矩阵流水线（采集 -> 差异化 -> 发布）"
    )
    parser.add_argument("--root", help="项目根目录，默认为当前目录")
    sub = parser.add_subparsers(dest="command", required=True)

    p_doctor = sub.add_parser("doctor", help="环境自检")
    p_doctor.set_defaults(func=cmd_doctor)

    p_run = sub.add_parser("run", help="跑完整流水线")
    p_run.add_argument("--dry-run", action="store_true", help="只打印计划，不落地不发布")
    p_run.add_argument("--skip-publish", action="store_true", help="跳过发布阶段")
    p_run.set_defaults(func=cmd_run)

    p_dedup = sub.add_parser("dedup", help="只跑差异化处理")
    p_dedup.add_argument("--dry-run", action="store_true", help="只打印 ffmpeg 命令")
    p_dedup.set_defaults(func=cmd_dedup)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

"""编排层：采集 -> 差异化 -> 发布，三阶段各自可单独跑，整条链路留一份可审计的 manifest。"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from . import collect as collect_stage
from . import dedup as dedup_stage
from . import publish as publish_stage


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def run(cfg, dry_run: bool = False, skip_publish: bool = False) -> dict:
    started = time.time()
    report: dict = {
        "started_at": _now(),
        "dry_run": dry_run,
        "stages": {},
    }

    candidates = collect_stage.collect(cfg, dry_run=dry_run)
    report["stages"]["collect"] = {
        "source": cfg.get("collect.source"),
        "count": len(candidates),
        "items": [
            {"id": c.source_id, "title": c.title, "path": str(c.local_path or c.remote_url)}
            for c in candidates
        ],
    }

    outputs = dedup_stage.process(cfg, candidates, dry_run=dry_run)
    report["stages"]["dedup"] = {
        "enabled": bool(cfg.get("dedup.enabled", True)),
        "count": len(outputs),
        "items": outputs,
    }

    if skip_publish:
        report["stages"]["publish"] = {"status": "skipped", "reason": "--skip-publish"}
    else:
        report["stages"]["publish"] = {"results": publish_stage.publish(cfg, outputs, dry_run)}

    report["finished_at"] = _now()
    report["elapsed_sec"] = round(time.time() - started, 2)

    manifest_path = cfg.path("paths.manifest")
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    report["manifest"] = str(manifest_path)
    return report


def doctor(cfg) -> list[tuple[str, bool, str]]:
    """环境自检：把「为什么跑不起来」在演示前一次性暴露出来。"""
    import shutil
    import sys

    checks: list[tuple[str, bool, str]] = []
    checks.append(("python >= 3.11", sys.version_info >= (3, 11), sys.version.split()[0]))

    ffmpeg = shutil.which("ffmpeg")
    checks.append(("ffmpeg 可用", ffmpeg is not None, ffmpeg or "未安装，去重阶段将失败"))

    input_dir: Path = cfg.path("paths.input_dir")
    checks.append(("投递箱目录存在", input_dir.exists(), str(input_dir)))

    cookie = cfg.path("publish.cookie_file")
    checks.append(("cookie 文件存在", cookie.exists(), str(cookie)))

    try:
        import tiktok_uploader  # noqa: F401

        checks.append(("tiktok-uploader 已安装", True, "可发布"))
    except Exception:
        checks.append(("tiktok-uploader 已安装", False, "pip install tiktok-uploader"))

    return checks

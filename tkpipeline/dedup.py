"""差异化处理：把一条成片按配置拼成 ffmpeg 滤镜链，产出可审阅、可复现的命令。

要点不是「随便加点噪声」，而是让每条产出在画面几何、时间轴、编码参数三个维度
都与母版不同，同时保持肉眼观感一致。所有参数进配置，换一批片子只需改数值。
"""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path


def build_filters(cfg) -> list[str]:
    """按开关顺序拼 vf 链。顺序有讲究：先几何、再时间轴、最后像素级扰动。"""
    filters: list[str] = []

    scale = float(cfg.get("dedup.scale", 1.0))
    if abs(scale - 1.0) > 1e-6:
        # 先缩后回到原尺寸，制造一次重采样，画面细节分布变化
        filters.append(f"scale=iw*{scale}:-2")
        filters.append("scale=1080:-2")

    if bool(cfg.get("dedup.mirror", False)):
        filters.append("hflip")

    speed = float(cfg.get("dedup.speed", 1.0))
    if abs(speed - 1.0) > 1e-6:
        filters.append(f"setpts=PTS/{speed}")

    noise = int(cfg.get("dedup.noise", 0))
    if noise > 0:
        filters.append(f"noise=alls={noise}:allf=t+u")

    return filters


def plan(src: Path, dst: Path, cfg) -> list[str]:
    """生成 ffmpeg 参数数组（不拼字符串，避免路径含空格/中文时被拆断）。"""
    vf = ",".join(build_filters(cfg))
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(src),
    ]
    if vf:
        cmd += ["-vf", vf]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        str(cfg.get("dedup.preset", "medium")),
        "-crf",
        str(cfg.get("dedup.crf", 23)),
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(dst),
    ]
    return cmd


def describe(cmd: list[str]) -> str:
    return " ".join(shlex.quote(part) for part in cmd)


def run(cmd: list[str], dry_run: bool = False) -> tuple[bool, str]:
    """执行或仅回显。dry_run 用于面试演示和首次校对参数。"""
    if dry_run:
        return True, describe(cmd)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    except FileNotFoundError:
        return False, "ffmpeg 未安装或不在 PATH"
    except subprocess.TimeoutExpired:
        return False, "ffmpeg 执行超时（30 分钟）"
    if proc.returncode != 0:
        return False, proc.stderr.strip()[-800:]
    return True, "ok"


def process(cfg, candidates, dry_run: bool = False) -> list[dict]:
    if not bool(cfg.get("dedup.enabled", True)):
        return []

    out_dir = cfg.path("paths.output_dir")
    if not dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)

    results: list[dict] = []
    for item in candidates:
        if item.local_path is None:
            results.append(
                {"source_id": item.source_id, "status": "skipped", "reason": "无本地文件"}
            )
            continue
        dst = out_dir / f"{item.source_id}_v1.mp4"
        cmd = plan(item.local_path, dst, cfg)
        ok, detail = run(cmd, dry_run=dry_run)
        results.append(
            {
                "source_id": item.source_id,
                "status": "planned" if dry_run else ("ok" if ok else "failed"),
                "output": str(dst),
                "command": describe(cmd),
                "detail": detail,
            }
        )
    return results

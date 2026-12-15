"""发布层：默认关闭，只有显式开启且存在 cookie 文件时才真正上传。

把发布做成独立适配器，是为了让整条流水线在无账号、无代理的环境下也能跑通演示，
面试时演示的是编排能力和策略，不是我的账号。
"""

from __future__ import annotations

from pathlib import Path


def preflight(cfg) -> list[str]:
    """返回阻断发布的问题列表，空列表表示可以发。"""
    problems: list[str] = []
    if not bool(cfg.get("publish.enabled", False)):
        problems.append("publish.enabled = false（发布默认关闭）")
    cookie = cfg.path("publish.cookie_file")
    if not cookie.exists():
        problems.append(f"cookie 文件不存在：{cookie}")
    if not str(cfg.get("publish.caption", "")).strip():
        problems.append("publish.caption 为空（没有文案不发）")
    return problems


def payload(cfg, outputs: list[dict]) -> list[dict]:
    """把上一步产物整理成发布队列，字段与 tiktok-uploader 的 upload_videos 对齐。"""
    videos: list[dict] = []
    caption = str(cfg.get("publish.caption", ""))
    product_id = str(cfg.get("publish.product_id", "")).strip()
    for row in outputs:
        if row.get("status") not in {"ok", "planned"}:
            continue
        item = {"path": row["output"], "description": caption}
        if product_id:
            item["product_id"] = product_id
        videos.append(item)
    return videos


def publish(cfg, outputs: list[dict], dry_run: bool = False) -> list[dict]:
    videos = payload(cfg, outputs)
    if not videos:
        return [{"status": "skipped", "reason": "没有可发布产物"}]

    problems = preflight(cfg)
    if dry_run or problems:
        return [
            {
                "status": "planned" if not problems else "blocked",
                "count": len(videos),
                "sample": videos[0],
                "problems": problems,
            }
        ]

    from tiktok_uploader.upload import TikTokUploader  # 延迟导入：没装也能跑前两段

    uploader = TikTokUploader(cookies=str(cfg.path("publish.cookie_file")))
    schedule = str(cfg.get("publish.schedule_utc", "")).strip()
    kwargs = {}
    if schedule:
        import datetime

        kwargs["schedule"] = datetime.datetime.fromisoformat(schedule)

    failed = uploader.upload_videos(videos=videos, **kwargs)
    return [
        {
            "status": "ok" if not failed else "partial",
            "submitted": len(videos) - len(failed),
            "failed": [v.get("video") or v.get("path") for v in (failed or [])],
        }
    ]


def cookie_hint() -> str:
    return (
        "导出方式：浏览器装 Get cookies.txt 扩展，登录 TikTok 后导出到 "
        "secrets/cookies.txt（该目录已被 .gitignore 排除）"
    )

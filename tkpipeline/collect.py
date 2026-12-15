"""素材采集：本地投递箱优先，数据源可切到 DouK-Downloader 的 Web API。

设计原则：采集层只产出「候选清单」，不负责下载逻辑之外的任何事，
这样换数据源（本地目录 / 第三方采集服务 / 自建爬虫）时下游完全不用改。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Candidate:
    source_id: str
    title: str
    local_path: Path | None = None
    remote_url: str = ""
    extra: dict = field(default_factory=dict)


def from_local(input_dir: Path, extensions: list[str], limit: int) -> list[Candidate]:
    """扫描投递箱目录，按修改时间倒序取前 N 条。"""
    if not input_dir.exists():
        return []
    allowed = {e.lower() for e in extensions}
    files = [
        p
        for p in input_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in allowed
    ]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        Candidate(source_id=p.stem, title=p.stem, local_path=p)
        for p in files[: max(0, limit)]
    ]


def from_douk(base: str, endpoint: str, limit: int, timeout: int = 30) -> list[Candidate]:
    """调用本地 DouK-Downloader 的 Web API 取候选作品。

    endpoint 需要按你本机启动后在 http://127.0.0.1:5555/docs 里看到的真实路径填写，
    参数也未做硬编码——不同版本接口会变，这里只做通用 JSON 转发。
    """
    if not endpoint:
        raise ValueError("collect.douk_endpoint 未配置，请先查 /docs 里的真实路径")

    import urllib.error
    import urllib.request

    url = f"{base.rstrip('/')}/{endpoint.lstrip('/')}"
    payload = json.dumps({"limit": limit}).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"DouK-Downloader 接口不可达：{exc}") from exc

    items = body.get("data") if isinstance(body, dict) else body
    if not isinstance(items, list):
        raise RuntimeError("接口返回结构不符合预期，请核对 /docs 的响应示例")

    out: list[Candidate] = []
    for row in items[:limit]:
        if not isinstance(row, dict):
            continue
        out.append(
            Candidate(
                source_id=str(row.get("id") or row.get("aweme_id") or ""),
                title=str(row.get("desc") or row.get("title") or ""),
                remote_url=str(row.get("url") or row.get("download_url") or ""),
                extra={"raw_keys": sorted(row.keys())},
            )
        )
    return out


def collect(cfg, dry_run: bool = False) -> list[Candidate]:
    source = str(cfg.get("collect.source", "local")).lower()
    limit = int(cfg.get("collect.limit", 5))

    if source == "douk":
        if dry_run:
            return []
        return from_douk(
            str(cfg.get("collect.douk_base")),
            str(cfg.get("collect.douk_endpoint")),
            limit,
        )

    return from_local(
        cfg.path("paths.input_dir"),
        list(cfg.get("collect.extensions", [".mp4"])),
        limit,
    )

# tk-pipeline

跨境电商 TikTok 短视频矩阵的**编排层**：把「采集选题 → 成片差异化 → 批量发布」三件重复劳动串成一条可配置、可审计的流水线，一个人管多账号。

> 定位说明：本项目不重复造轮子。采集、生成、发布分别复用成熟开源组件（见文末致谢），本仓库负责的是**串联方式、去重策略、配置化与可观测性**——也就是真正决定这套流程能不能日常跑下去的部分。

## 为什么需要编排层

单点工具能跑通一次，跑不成一门生意。批量运营的真实瓶颈在三个地方：

1. **素材进来以后没人管分类和去重**，同一批素材重复上传，账号被判低质；
2. **每一步都要人守着**，剪完手动传、传完手动记，一天做不了几条；
3. **出问题无法回溯**，哪条传过、哪条失败、用了什么参数，全在脑子里。

所以这里的核心不是「会用 ffmpeg」，而是把每个阶段做成**可单跑、可 dry-run、留 manifest** 的模块。

## 架构

```mermaid
flowchart LR
    A[素材投递箱<br/>assets/inbox] --> B[采集层<br/>collect]
    B -->|候选清单| C[差异化层<br/>dedup]
    C -->|成片| D[发布层<br/>publish]
    D --> E[manifest.json<br/>可审计记录]
    F[(DouK-Downloader<br/>Web API)] -.可选数据源.-> B
    G[(MoneyPrinterTurbo<br/>成片生成)] -.前置.-> A
```

三个阶段解耦：采集层只产出 `Candidate` 清单，差异化层只吃清单、只吐成片，发布层只吃成片。换数据源、换去重参数、换发布账号，互不影响。

## 目录

```
tk-pipeline/
├── tkpipeline/
│   ├── config.py      # TOML 配置加载 + 默认值合并
│   ├── collect.py     # 素材采集（本地投递箱 / DouK Web API）
│   ├── dedup.py       # ffmpeg 滤镜链拼装、执行、dry-run
│   ├── publish.py     # 发布适配器 + 前置校验
│   ├── pipeline.py    # 三阶段编排、manifest、doctor 自检
│   └── cli.py         # python -m tkpipeline doctor/run/dedup
├── config.example.toml
├── docs/
│   ├── architecture.md   # 各阶段设计取舍
│   └── dedup-tuning.md   # 去重参数怎么调、调到什么程度算够
└── assets/inbox/         # 素材投递箱（不提交成片）
```

## 快速开始

```bash
# 1. 配置
cp config.example.toml config.toml     # Windows: copy config.example.toml config.toml

# 2. 环境自检（会明确告诉你缺什么）
py -3 -m tkpipeline doctor

# 3. 空跑一遍，看编排是否正常（不需要 ffmpeg、不需要账号）
py -3 -m tkpipeline run --dry-run

# 4. 放几个 mp4 进 assets/inbox，只跑去重，先看命令再落地
py -3 -m tkpipeline dedup --dry-run
py -3 -m tkpipeline dedup
```

`--dry-run` 会完整走一遍编排逻辑并打印每一步的 ffmpeg 命令，但不落地文件、不上传。演示和 review 参数都靠它。

## 输出示例

```json
{
  "collect": {"source": "local", "count": 3, "items": [{"id": "clip_001", "title": "clip_001", "path": "..."}]},
  "dedup": {
    "enabled": true,
    "count": 3,
    "items": [{
      "source_id": "clip_001",
      "status": "planned",
      "command": "ffmpeg -hide_banner -loglevel error -y -i assets/inbox/clip_001.mp4 -vf scale=iw*1.02:-2,scale=1080:-2,hflip,setpts=PTS/1.03,noise=alls=3:allf=t+u -c:v libx264 -preset medium -crf 23 ..."
    }]
  },
  "publish": {"results": [{"status": "blocked", "count": 3, "problems": ["publish.enabled = false（发布默认关闭）"]}]}
}
```

`build/manifest.json` 留完整记录：每条素材走了什么参数、产物在哪、发布是否被拦截、为什么被拦截。

## 设计取舍

| 决定 | 原因 |
|---|---|
| 发布默认 `enabled = false` | 发布是不可逆动作，必须显式开启；演示环境永远不碰真实账号 |
| 配置用 TOML + 标准库 `tomllib` | 不引入 PyYAML，`py -3 -m` 直接能跑，面试现场不用先装包 |
| `publish` 里延迟 import | 没装 tiktok-uploader 也能跑完前两段，环境不完整不影响演示 |
| ffmpeg 用参数数组不用字符串 | 路径含中文/空格时不会被打断（`C:\Users\谢老板\...` 就是活例子） |
| 所有阶段可单跑 | 调参时只重跑一段，不必整条链路重来 |

## 路线图

- [ ] 接入 MoneyPrinterTurbo 的 `/api/v1/videos`，把「生成」也纳入编排
- [ ] 账号维度调度：一个账号一份 cookie，配代理池与发布间隔
- [ ] 发布结果回写 SQLite，做「已发/未发/失败」去重台账
- [ ] 用 ffprobe 校验产出时长、分辨率、码率，不过关直接拦截

## 合规边界

- 只处理**自有版权或已获授权**的素材；搬运他人作品涉及侵权，本项目不提供该能力的便利化封装。
- TikTok 网页端上传属非官方接口，存在账号风控风险；生产使用需自备代理与账号隔离策略，并对发布频率做保守限制。
- 仓库不包含任何 cookie、密钥与账号信息，`secrets/`、`config.toml` 均已在 `.gitignore` 中排除。

## 致谢

本项目的编排思路来自对以下开源项目的实际使用，各阶段能力归原作者：

- [JoeanAmier/TikTokDownloader](https://github.com/JoeanAmier/TikTokDownloader) — 抖音/TikTok 采集与 Web API
- [harry0703/MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) — 短视频生成
- [wkaisertexas/tiktok-uploader](https://github.com/wkaisertexas/tiktok-uploader) — 网页端上传与定时发布

# sound-lib · 音乐素材分享站

一个轻量的音乐素材浏览 / 播放 / 下载站。提供素材卡片（波形、调性、BPM、时长、Energy、Quality）、网格/列表切换、多维筛选，以及音频 / ABC 乐谱 / MIDI 下载。

## 本地运行

```bash
# 需要本地有 audio/ abc/ midi/ 三个目录（不进 git，见下）
python3 server.py
# 打开 http://localhost:8766/
```

`server.py` 只做静态文件服务，并给 `.opus` 设置 `audio/ogg` MIME（支持 Range 拖动定位）。仅供本地调试，不要直接对公网暴露。

## 部署：前端 Workers 静态站 + 音频本机 Tunnel（初期）

```text
访客 → Cloudflare Worker sound-lib（只发布 dist/index.html，自动构建）
            ↓ 音频/ABC/MIDI
     audio 域名 → Cloudflare Tunnel → 本机 media_server.py（全局 5Mbps 限速，只读）
```

自动构建（已用 `cf builds workers edit` 配置，查日志用 `cf builds list/logs`）：

- 构建命令：`npm ci && npm run build`（`scripts/build.mjs` 用 esbuild 压缩混淆 `index.html` → `dist/`）
- 部署命令：`npx wrangler deploy`（`wrangler.jsonc` 的 `assets.directory=./dist`，只上传产物，源码不公开）
- 预览分支同理（部署命令 `npx wrangler preview`）

已对接（2026-12-29）：

- 前端 `https://sound.getdone.cc`，`MEDIA_BASE` 默认 `https://audio.getdone.cc`；本地调试可用 `?media=http://127.0.0.1:8766` 覆盖，播放与下载共用 `dlUrl()` 一处。
- Tunnel `soundlib-audio`（ remotely-managed，`1b0ecb26-aa9b-473d-bbc1-f41c300aef31`）：ingress `audio.getdone.cc → http://127.0.0.1:8767`，DNS `audio.getdone.cc` CNAME 到该隧道（proxied）。
- 本机常驻（用户级 systemd）：`soundlib-media.service`（`media_server.py --rate-mbps 5`，全局共享 5Mbps）+ `soundlib-tunnel.service`（`cf tunnels run <id>`），均 `enable` 自启、崩溃自动重启。

手动起停：`systemctl --user start|stop|restart soundlib-media soundlib-tunnel`，查日志 `journalctl --user -u soundlib-media -f`。`deploy/cloudflared.example.yml` 为模板，线上以 remotely-managed 配置为准。

`media_server.py` 只放行 `audio/abc/midi` 三个目录对应扩展名，禁目录列表与路径穿越，支持 Range，并返回长缓存头（365 天 immutable）。

注意：本机一关机音频即不可用；上行被锁在 5Mbps、命中边缘缓存后不走本机。真有流量再迁 R2，只需改 `MEDIA_BASE`。

## 数据来源

- 索引：`data/tracks.json`（168 首，由 `168首音乐标签索引.csv` 转换）
- 音频：`audio/<编号>.opus`（Opus 96k，来自腾讯网盘「纯音乐-Opus-96k」）
- ABC 乐谱：`abc/<编号>.abc`（第三、四批，96 首）
- MIDI：`midi/<编号>.mid`（第三、四批，96 首）

当前状态：索引 168 首，本地音频齐全 129 首，其余 39 首待同步补齐（UI 会标注「待上传」）。

## 目录结构

```
index.html          # 单页应用源码（流光卡片 + 真实波形 + 底部单行播放条）
scripts/build.mjs   # 构建：压缩混淆 -> dist/index.html
wrangler.jsonc      # 只发布 dist 的静态站配置
package.json        # 构建脚本入口（npm run build）
server.py           # 本地调试静态服务（8766，仅本机，不要对公网）
media_server.py     # 只读限速媒体服务（8767，全局 5Mbps，给 Tunnel 转发）
deploy/
  cloudflared.example.yml  # Tunnel ingress 模板
data/
  tracks.json       # 168 首索引数据
  peaks.json        # 真实波形峰值（129 首）
tools/
  extract_peaks.py  # 波形峰值提取
audio/ abc/ midi/   # 本地文件，.gitignore 排除
dist/               # 构建产物（自动生成，不进 git、不直接维护）
```

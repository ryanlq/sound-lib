# sound-lib · 音乐素材分享站

一个轻量的音乐素材浏览 / 播放 / 下载站。提供素材卡片（波形、调性、BPM、时长、Energy、Quality）、网格/列表切换、多维筛选，以及音频 / ABC 乐谱 / MIDI 下载。

## 本地运行

```bash
# 需要本地有 audio/ abc/ midi/ 三个目录（不进 git，见下）
python3 server.py
# 打开 http://localhost:8766/
```

`server.py` 只做静态文件服务，并给 `.opus` 设置 `audio/ogg` MIME（支持 Range 拖动定位）。仅供本地调试，不要直接对公网暴露。

## 部署：前端 Cloudflare Pages + 音频本机 Tunnel（初期）

```text
访客 → Cloudflare Pages（index.html）
            ↓ 音频/ABC/MIDI
     audio 域名 → Cloudflare Tunnel → 本机 media_server.py（全局 5Mbps 限速，只读）
```

1. 前端部署到 Pages 后，把 `index.html` 里 `MEDIA_BASE` 从留空改为音频域名（如 `https://audio.example.com`）；留空时测试可用 `?media=https://audio.example.com` 临时覆盖，已有 `audio/*.opus` 等相对路径一处生效。
2. 本机起限速媒体服务（只读，仅监听回环）：

   ```bash
   python3 media_server.py --rate-mbps 5   # 全局共享 5Mbps，不是每连接
   ```

   它只放行 `audio/abc/midi` 三个目录对应扩展名，禁目录列表与路径穿越，支持 Range，并返回长缓存头（365 天 immutable）。
3. 按 `deploy/cloudflared.example.yml` 配 Tunnel ingress 指向 `127.0.0.1:8767`。

注意：本机一关机音频即不可用；上行被锁在 5Mbps、命中边缘缓存后不走本机。真有流量再迁 R2，只需改 `MEDIA_BASE`。

## 数据来源

- 索引：`data/tracks.json`（168 首，由 `168首音乐标签索引.csv` 转换）
- 音频：`audio/<编号>.opus`（Opus 96k，来自腾讯网盘「纯音乐-Opus-96k」）
- ABC 乐谱：`abc/<编号>.abc`（第三、四批，96 首）
- MIDI：`midi/<编号>.mid`（第三、四批，96 首）

当前状态：索引 168 首，本地音频齐全 129 首，其余 39 首待同步补齐（UI 会标注「待上传」）。

## 目录结构

```
index.html          # 单页应用（流光卡片 + 真实波形 + 底部单行播放条）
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
```

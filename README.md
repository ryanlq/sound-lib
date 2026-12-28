# SoundLib · 音乐素材分享站

一个轻量的音乐素材浏览 / 播放 / 下载站。提供素材卡片（波形、调性、BPM、时长、Energy、Quality）、网格/列表切换、多维筛选，以及音频 / ABC 乐谱 / MIDI 下载。

## 本地运行

```bash
# 需要本地有 audio/ abc/ midi/ 三个目录（不进 git，见下）
python3 server.py
# 打开 http://localhost:8765/
```

`server.py` 只做静态文件服务，并给 `.opus` 设置 `audio/ogg` MIME。

## 数据来源

- 索引：`data/tracks.json`（168 首，由 `168首音乐标签索引.csv` 转换）
- 音频：`audio/<编号>.opus`（Opus 96k，来自腾讯网盘「纯音乐-Opus-96k」）
- ABC 乐谱：`abc/<编号>.abc`（第三、四批，96 首）
- MIDI：`midi/<编号>.mid`（第三、四批，96 首）

当前状态：索引 168 首，本地音频齐全 129 首，其余 39 首待同步补齐（UI 会标注「待上传」）。

## 目录结构

```
index.html      # 单页应用（当前演示版，逐步重构中）
server.py       # 本地静态服务（端口 8765）
data/
  tracks.json   # 168 首索引数据
tools/
  extract_peaks.py  # 波形峰值提取（批次4）
audio/ abc/ midi/   # 本地文件，.gitignore 排除
```

## 已知问题（按批次改进中）

见 git 提交历史，批次 1–6 依次处理：时长格式与数据对齐 → 播放状态统一 → 卡片压缩 → 真实波形 → 筛选/移动端 → 无障碍。

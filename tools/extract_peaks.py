#!/usr/bin/env python3
"""从 opus 音频提取波形峰值，生成 data/peaks.json。

每首取 N=80 个等距窗口的最大绝对振幅，归一化到 0..1（保留两个峰值/窗口做法的简化版）。
用法: python3 tools/extract_peaks.py [--points 80] [--tracks data/tracks.json] [--audio-dir audio] [--out data/peaks.json]
依赖: ffmpeg / ffprobe（系统已装）
"""
import argparse, json, subprocess, sys, os

def probe_duration(path):
    out = subprocess.run(
        ['ffprobe','-v','error','-show_entries','format=duration','-of','json', path],
        capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)['format']['duration'])

def decode_mono(path, sr=8000):
    # 解码单声道 8kHz 原始 float32，峰值提取足够用，速度快
    p = subprocess.run(
        ['ffmpeg','-v','error','-i', path, '-ac','1','-ar',str(sr),'-f','f32le','-'],
        capture_output=True, check=True)
    import array
    a = array.array('f')
    a.frombytes(p.stdout)
    return a, sr

def peaks_for(path, points=80):
    dur = probe_duration(path)
    samples, sr = decode_mono(path)
    total = len(samples)
    if total == 0 or dur <= 0:
        return [0.0]*points, dur
    win = total / points
    vals = []
    for i in range(points):
        s = int(i*win); e = int((i+1)*win)
        if e <= s: e = s+1
        seg = samples[s:e]
        if not seg:
            vals.append(0.0); continue
        m = max(abs(x) for x in seg)
        vals.append(round(float(m), 4))
    mx = max(vals) if vals else 1.0
    if mx > 0:
        vals = [round(v/mx, 4) for v in vals]
    return vals, dur

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--points', type=int, default=80)
    ap.add_argument('--tracks', default='data/tracks.json')
    ap.add_argument('--audio-dir', default='audio')
    ap.add_argument('--out', default='data/peaks.json')
    args = ap.parse_args()

    tracks = json.load(open(args.tracks, encoding='utf-8'))
    out = {}
    ok = skip = 0
    for t in tracks:
        tid = t['id']
        path = os.path.join(args.audio_dir, tid + '.opus')
        if not os.path.exists(path):
            skip += 1
            continue
        try:
            vals, dur = peaks_for(path, args.points)
            out[tid] = vals
            ok += 1
            print(f"OK {tid} dur={dur:.1f} peaks={len(vals)} max={max(vals) if vals else 0}")
        except Exception as e:
            print(f"FAIL {tid}: {e}", file=sys.stderr)
            skip += 1
    json.dump(out, open(args.out, 'w', encoding='utf-8'), ensure_ascii=False)
    print(f"done ok={ok} skip={skip} -> {args.out}")

if __name__ == '__main__':
    main()

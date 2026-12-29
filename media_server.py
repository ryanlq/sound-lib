#!/usr/bin/env python3
"""本机只读媒体服务：只暴露 audio/ abc/ midi/，全局共享限速。

设计（初期）：
- 只允许 GET/HEAD，路径只认 audio|abc|midi 三个目录下的对应扩展名
- 禁止目录列表、禁止 .. 穿越、其余路径一律 404
- 全局限速：一个全局 token bucket（所有连接共享），默认 5Mbps = 625000 B/s
  单连接不另行限速，这样总上行不会被叠加打满；可用 --rate-mbps 调整
- 支持 Range（浏览器读时长/拖动），返回长缓存头给 Cloudflare 边缘缓存
- 仅监听回环（给 Cloudflare Tunnel 转发），不要直接把端口暴露公网

运行：
    python3 media_server.py                 # 默认 127.0.0.1:8767，5 Mbps
    python3 media_server.py --rate-mbps 5
    python3 media_server.py --host 127.0.0.1 --port 8767

前端配套：index.html 中 dlUrl() 的 MEDIA_BASE 留空=同域本地调试，
上线时指向音频域名即可，无需改其他代码。
"""
import argparse
import mimetypes
import os
import re
import socketserver
import threading
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import unquote, urlparse

mimetypes.add_type('audio/ogg', '.opus')
mimetypes.add_type('audio/ogg', '.oga')
mimetypes.add_type('audio/midi', '.mid')
mimetypes.add_type('text/vnd.abc', '.abc')

# 前缀 -> 允许的扩展名（小写）
ALLOWED = {
    'audio': {'.opus', '.ogg', '.oga'},
    'abc': {'.abc'},
    'midi': {'.mid'},
}
CHUNK = 65536
# 文件名安全字符：编号形如 01-kezhan-a / b3-dongfang-01，足够覆盖现有库
SAFE_NAME = re.compile(r'^[A-Za-z0-9._-]+$')


class GlobalRateLimiter:
    """全局共享 token bucket：所有连接共用一个速率上限。"""

    def __init__(self, bytes_per_second: float):
        self.rate = max(1024.0, float(bytes_per_second))
        self.capacity = self.rate  # 允许 1 秒突发额度，避免小请求被过度节流
        self._tokens = self.capacity
        self._last = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self, n: int) -> None:
        """等待拿到 n 字节的发送权（n 超过容量时分片等待）。"""
        remaining = int(n)
        while remaining > 0:
            take = min(remaining, int(self.capacity) or 1)
            with self._lock:
                now = time.monotonic()
                elapsed = now - self._last
                self._last = now
                self._tokens = min(self.capacity, self._tokens + elapsed * self.rate)
                if self._tokens >= take:
                    self._tokens -= take
                    wait = 0.0
                else:
                    deficit = take - self._tokens
                    wait = deficit / self.rate
                    # 预扣：把等待时间折算掉，让并发请求排队到未来时刻
                    self._tokens = 0.0
                    self._last = now + wait
            if wait > 0:
                time.sleep(wait)
            remaining -= take


LIMITER: GlobalRateLimiter | None = None
ROOT = os.getcwd()


class MediaHandler(BaseHTTPRequestHandler):
    server_version = 'SoundLibMedia/1.0'
    protocol_version = 'HTTP/1.1'

    # ---- 工具 ----
    def log_message(self, fmt, *args):  # 保持与原 server.py 一致的简洁日志（默认即可）
        super().log_message(fmt, *args)

    def _deny(self, code=404):
        body = b'Not Found\n' if code == 404 else b'Method Not Allowed\n'
        self.send_response(code)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        if self.command != 'HEAD':
            try:
                self.wfile.write(body)
            except BrokenPipeError:
                pass

    def _resolve(self):
        """返回 (filepath, prefix) 或 (None, None)；严格只放行三目录。"""
        parsed = urlparse(self.path)
        rel = unquote(parsed.path).lstrip('/')
        parts = [p for p in rel.split('/') if p not in ('', '.')]
        if len(parts) != 2:
            return None, None
        prefix, filename = parts
        if prefix not in ALLOWED:
            return None, None
        if '..' in parts or not SAFE_NAME.match(filename):
            return None, None
        ext = os.path.splitext(filename)[1].lower()
        if ext not in ALLOWED[prefix]:
            return None, None
        base = os.path.realpath(os.path.join(ROOT, prefix))
        full = os.path.realpath(os.path.join(base, filename))
        # 防软链/穿越逃逸出目标目录
        if os.path.commonpath([full, base]) != base:
            return None, None
        if not os.path.isfile(full):
            return None, None
        return full, prefix

    # ---- 主处理 ----
    def do_GET(self):
        self._serve(head_only=False)

    def do_HEAD(self):
        self._serve(head_only=True)

    def do_POST(self):
        self._deny(405)

    do_PUT = do_POST
    do_DELETE = do_POST
    do_PATCH = do_POST

    def _serve(self, head_only: bool):
        full, prefix = self._resolve()
        if full is None:
            self._deny(404)
            return
        # ?download=1 时强制附件下载（跨域时浏览器忽略 download 属性，必须靠此头）
        from urllib.parse import parse_qs
        _dl = parse_qs(urlparse(self.path).query).get('download', [''])[0]
        want_download = _dl in ('1', 'true')

        size = os.path.getsize(full)
        range_header = self.headers.get('Range')
        start, end = 0, size - 1
        is_range = False
        if range_header:
            m = re.match(r'bytes=(\d*)-(\d*)', range_header)
            if m:
                is_range = True
                if m.group(1):
                    start = int(m.group(1))
                if m.group(2):
                    end = int(m.group(2))
                if end >= size:
                    end = size - 1
        if start > end:
            self.send_response(416)
            self.send_header('Content-Range', f'bytes */{size}')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return

        length = end - start + 1
        content_type, _ = mimetypes.guess_type(full)
        if content_type is None:
            content_type = 'application/octet-stream'

        self.send_response(206 if is_range else 200)
        self.send_header('Content-Type', content_type)
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.send_header('Content-Length', str(length))
        # 文件内容不变，给边缘/CDN 长缓存（365 天，与文件名绑定）
        self.send_header('Cache-Control', 'public, max-age=31536000, immutable')
        self.send_header('Access-Control-Allow-Origin', '*')
        if want_download:
            fname = os.path.basename(full)
            self.send_header('Content-Disposition', f'attachment; filename="{fname}"')
        self.end_headers()

        if head_only:
            return

        assert LIMITER is not None
        with open(full, 'rb') as f:
            f.seek(start)
            remaining = length
            while remaining > 0:
                n = min(CHUNK, remaining)
                limiter_acquire_before_read = LIMITER.acquire(n)
                chunk = f.read(n)
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except BrokenPipeError:
                    break
                remaining -= len(chunk)


class ThreadingTCPServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    global LIMITER, ROOT
    ap = argparse.ArgumentParser(description='SoundLib 只读限速媒体服务')
    ap.add_argument('--host', default='127.0.0.1', help='监听地址（默认回环，仅供 Tunnel 转发）')
    ap.add_argument('--port', type=int, default=8767, help='监听端口（默认 8767）')
    ap.add_argument('--rate-mbps', type=float, default=5.0, help='全局总限速 Mbps（默认 5）')
    ap.add_argument('--root', default=os.getcwd(), help=' media 根目录（含 audio/ abc/ midi/）')
    args = ap.parse_args()

    ROOT = os.path.realpath(args.root)
    rate_bps = args.rate_mbps * 1_000_000 / 8.0
    LIMITER = GlobalRateLimiter(rate_bps)

    for d in ALLOWED:
        p = os.path.join(ROOT, d)
        print(f'  {d}: {p} (exists={os.path.isdir(p)})', flush=True)

    with ThreadingTCPServer((args.host, args.port), MediaHandler) as httpd:
        print(f'Media serving on http://{args.host}:{args.port}/ '
              f'rate={args.rate_mbps:g} Mbps ({int(rate_bps)} B/s, global)', flush=True)
        httpd.serve_forever()


if __name__ == '__main__':
    main()

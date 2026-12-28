import http.server, socketserver, mimetypes, os, re
mimetypes.add_type('audio/ogg', '.opus')
mimetypes.add_type('audio/ogg', '.oga')
PORT=8766

class H(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        super().end_headers()

    def send_file_range(self, path):
        # 支持 Range 请求，浏览器才能读取 opus 时长并拖动定位
        size = os.path.getsize(path)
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
        length = end - start + 1
        content_type, _ = mimetypes.guess_type(path)
        if content_type is None:
            content_type = 'application/octet-stream'
        self.send_response(206 if is_range else 200)
        self.send_header('Content-Type', content_type)
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.send_header('Content-Length', str(length))
        self.end_headers()
        with open(path, 'rb') as f:
            f.seek(start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(65536, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except BrokenPipeError:
                    break
                remaining -= len(chunk)

    def do_GET(self):
        # 仅对媒体文件走 Range，其余走默认静态处理
        path = self.translate_path(self.path.split('?')[0])
        if os.path.isfile(path) and path.endswith(('.opus', '.ogg', '.oga')):
            self.send_file_range(path)
            return
        super().do_GET()

socketserver.TCPServer.allow_reuse_address = True
with socketserver.ThreadingTCPServer(('', PORT), H) as httpd:
    print(f'Serving on http://localhost:{PORT}/', flush=True)
    httpd.serve_forever()

import http.server, socketserver, mimetypes
mimetypes.add_type('audio/ogg', '.opus')
mimetypes.add_type('audio/ogg', '.oga')
PORT=8765
class H(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin','*')
        super().end_headers()
socketserver.TCPServer.allow_reuse_address=True
with socketserver.TCPServer(('',PORT),H) as httpd:
    print('Serving on http://localhost:%d/' % PORT, flush=True)
    httpd.serve_forever()
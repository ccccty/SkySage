# -*- coding: utf-8 -*-
"""Sketchfab OAuth2 回调接收器：监听 127.0.0.1:8765，把 code/state 落到文件。"""
import http.server, socketserver, urllib.parse, json, os, datetime

OUT = r'D:\work\天穹谋断\破甲\_data\sketchfab_oauth.json'
PORT = 8765

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        if parsed.path.startswith('/callback'):
            code = (qs.get('code') or [''])[0]
            state = (qs.get('state') or [''])[0]
            err = (qs.get('error') or [''])[0]
            rec = {'received_at': datetime.datetime.now().isoformat(), 'code': code,
                   'state': state, 'error': err, 'path': self.path}
            os.makedirs(os.path.dirname(OUT), exist_ok=True)
            with open(OUT, 'w', encoding='utf-8') as f:
                json.dump(rec, f, ensure_ascii=False, indent=1)
            body = ('<html><head><meta charset="utf-8"><title>授权完成</title></head>'
                    '<body style="font-family:system-ui;padding:40px">'
                    '<h2>授权已完成</h2><p>可以关闭这个窗口，回到 DSH 继续。</p>'
                    '<p style="color:#888;font-size:12px">code 已写入本地文件</p></body></html>')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(body.encode('utf-8'))
        else:
            self.send_response(404); self.end_headers()

    def log_message(self, fmt, *args):
        print('CALLBACK', fmt % args, flush=True)

socketserver.TCPServer.allow_reuse_address = True
with socketserver.TCPServer(('127.0.0.1', PORT), H) as httpd:
    print('listening on 127.0.0.1:%d' % PORT, flush=True)
    httpd.serve_forever()

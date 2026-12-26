# -*- coding: utf-8 -*-
"""本地实时更新服务：网页点击「更新」-> 抓取58同城最新数据并重建网页。
仅监听 127.0.0.1，支持 CORS 以便内置预览页面调用。
"""
import json
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import update_data

PORT = 8765
_lock = threading.Lock()
_last = {'status': 'idle', 'result': None}


class Handler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Cache-Control', 'no-store')

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self._cors()
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        if self.path.startswith('/api/status'):
            self._json({'ok': True, 'service': 'atlas-updater', 'last': _last})
            return
        if self.path.startswith('/api/update'):
            if not _lock.acquire(blocking=False):
                self._json({'ok': False, 'busy': True, 'message': '正在更新中，请稍候'}, 429)
                return
            try:
                _last['status'] = 'running'
                res = update_data.run_update()
                _last['status'] = 'done' if res['ok'] else 'failed'
                _last['result'] = res
                self._json(res)
            except Exception as e:
                _last['status'] = 'error'
                self._json({'ok': False, 'message': str(e), 'trace': traceback.format_exc()[-600:]}, 500)
            finally:
                _lock.release()
            return
        self._json({'ok': False, 'message': 'not found'}, 404)

    def log_message(self, fmt, *args):
        print('[updater]', self.address_string(), fmt % args, flush=True)


if __name__ == '__main__':
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    print(f'atlas update server listening on http://127.0.0.1:{PORT}', flush=True)
    server.serve_forever()

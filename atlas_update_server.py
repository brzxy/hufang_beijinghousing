# -*- coding: utf-8 -*-
"""本地实时更新服务：网页点击「更新」-> 后台抓取最新房价并重建网页。
仅监听 127.0.0.1，支持 CORS；提供细粒度进度供前端展示进度条。
接口：/api/status 查询进度、/api/update 启动更新、/api/data 获取最新数据快照。
"""
import json
import os
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import update_data

PORT = 8765
BASE = os.path.dirname(os.path.abspath(__file__))
_lock = threading.Lock()
_state = {
    'status': 'idle',
    'progress': {'step': '就绪', 'percent': 0, 'detail': '等待更新', 'done': 0, 'total': 16},
    'log': [],
    'result': None,
    'startedAt': None,
    'finishedAt': None,
}


def _log(msg):
    ts = time.strftime('%H:%M:%S')
    _state['log'].append(f'[{ts}] {msg}')
    _state['log'] = _state['log'][-40:]


def _progress(step, percent, detail, done=0, total=16):
    _state['progress'] = {
        'step': step, 'percent': round(percent, 1), 'detail': detail,
        'done': done, 'total': total,
    }
    _log(f'{step} · {detail}')


def _run():
    _state['status'] = 'running'
    _state['startedAt'] = time.strftime('%Y-%m-%d %H:%M:%S')
    _state['finishedAt'] = None
    _state['result'] = None
    _state['log'] = []
    try:
        res = update_data.run_update(force=True, progress_cb=_progress)
        _state['result'] = res
        _state['status'] = 'done' if res.get('ok') else 'failed'
        if res.get('ok'):
            _progress('更新完成', 100, f"{res['updated']}/{res['total']}区 · {res['source']} · {res['generatedAt']}")
        else:
            _log('更新未成功：' + str(res.get('message', '数据源限流')))
    except Exception as e:
        _state['status'] = 'error'
        _state['result'] = {'ok': False, 'message': str(e)}
        _log('异常：' + str(e))
        _log(traceback.format_exc()[-400:])
    finally:
        _state['finishedAt'] = time.strftime('%Y-%m-%d %H:%M:%S')


def _safe_run():
    try:
        _run()
    except Exception as e:
        _state['status'] = 'error'
        _log('线程异常：' + str(e))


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
        p = self.path.split('?')[0]
        if p == '/api/status':
            self._json({'ok': True, 'service': 'atlas-updater', **_state})
            return
        if p == '/api/data':
            path = os.path.join(BASE, 'beijing_atlas_data.js')
            if not os.path.exists(path):
                self._json({'ok': False, 'message': '数据快照不存在'}, 404)
                return
            body = open(path, 'rb').read()
            self.send_response(200)
            self._cors()
            self.send_header('Content-Type', 'application/javascript; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if p == '/api/update':
            if not _lock.acquire(blocking=False):
                self._json({'ok': False, 'busy': True, 'message': '正在更新中，请稍候', **_state}, 202)
                return
            def _worker():
                try:
                    _safe_run()
                finally:
                    _lock.release()
            threading.Thread(target=_worker, daemon=True).start()
            self._json({'ok': True, 'started': True, 'message': '已启动实时更新'})
            return
        self._json({'ok': False, 'message': 'not found'}, 404)

    def do_POST(self):
        self.do_GET()

    def log_message(self, fmt, *args):
        print('[updater]', self.address_string(), fmt % args, flush=True)


if __name__ == '__main__':
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    print(f'atlas update server listening on http://127.0.0.1:{PORT}', flush=True)
    server.serve_forever()

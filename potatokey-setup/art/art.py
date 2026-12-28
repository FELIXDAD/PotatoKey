# 用宣传片的同一套画法导出安装界面素材：python art.py。只读宣传片源码，只用 CPU。
# 改自 动画_时停变身/实机段/源码/art.py
import argparse, base64, json, os, pathlib, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
here = pathlib.Path(__file__).resolve().parent; out = here / 'png'; out.mkdir(exist_ok=True)
root = here.parents[2] / '测试与打包产物' / '动画_时停变身'
src = (root / '源码' / 'render.py').read_text('utf8')
body = src[src.index('prod = here.parent.parent'):src.index('html = s.encode')]
body = body.replace("panels = here / '_panels.html'", "panels = out / '_panels.html'")
ns = dict(here=root / '源码', o=argparse.Namespace(mb=1, q=1, ver=10, jpg=.94), subprocess=subprocess, sys=sys, str=str, out=out)
exec(compile(body, 'render_head', 'exec'), ns)
s = ns['s']
i = s.rindex('const U=new URLSearchParams')
s = s[:i] + (pathlib.Path(__file__).with_name('art.js').read_text('utf8')) + '\n</script>'
html = s.encode('utf8'); got = {}; errs = []; done = threading.Event()
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        ok = self.path.startswith('/art'); self.send_response(200 if ok else 404)
        self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers()
        if ok: self.wfile.write(html)
    def do_POST(self):
        d = self.rfile.read(int(self.headers['Content-Length'])); n = self.path[1:]
        if n == 'err': errs.append(d.decode('utf8', 'ignore')); done.set()
        elif n == 'done': done.set()
        else: (out / (n + '.png')).write_bytes(d); got[n] = len(d)
        self.send_response(204); self.end_headers()
srv = ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
tmp = tempfile.mkdtemp(prefix='pk_art_')
chrome = os.path.join(os.environ['ProgramFiles'], 'Google', 'Chrome', 'Application', 'chrome.exe')
p = subprocess.Popen([chrome, '--headless=new', '--disable-gpu', f'--user-data-dir={tmp}', f'http://127.0.0.1:{srv.server_port}/art'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ok = done.wait(100)
subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print(ok, errs, got)

# 图标
import struct
sizes = [256, 128, 64, 48, 32, 24, 16]; blobs = [(out / f'icon{n}.png').read_bytes() for n in sizes]
at = 6 + 16 * len(sizes); head = struct.pack('<HHH', 0, 1, len(sizes))
for n, b in zip(sizes, blobs): head += struct.pack('<BBBBHHII', n % 256, n % 256, 0, 0, 1, 32, len(b), at); at += len(b)
(here / 'key.ico').write_bytes(head + b''.join(blobs))
for n in sizes: (out / f'icon{n}.png').unlink()
print(sum(p.stat().st_size for p in out.glob('*.png')))
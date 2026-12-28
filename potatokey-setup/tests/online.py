"""在线更新的整套测试：本机假网站 + 临时密钥 + 隔离的 Blender（单独的 Windows 桌面）。
python online.py          用到 测试与打包产物/MotionQA/run346.py 的沙盒"""
from pathlib import Path
import base64, functools, hashlib, http.server, json, os, re, shutil, struct, subprocess, sys, tempfile, threading, zipfile
here = Path(__file__).resolve().parent
src = here.parents[1] / 'potato_motion'
out = here.parents[2] / '测试与打包产物'
qa = out / 'MotionQA'
node = shutil.which('node') or str(Path.home() / '.surehand/node/node.exe')
tag = 'online' + str(os.getpid())
tmp = Path(tempfile.mkdtemp(prefix='pk-online-'))
JS = r'''const c=require("crypto"),fs=require("fs");const k=c.generateKeyPairSync("rsa",{modulusLength:3072});const j=k.publicKey.export({format:"jwk"});
const e=Buffer.from(j.e,"base64url"),n=Buffer.from(j.n,"base64url"),h=Buffer.alloc(24);[0x31415352,n.length*8,e.length,n.length].forEach((v,i)=>h.writeUInt32LE(v,4*i));
const d=process.argv[1];fs.writeFileSync(d+"/blob",Buffer.concat([h,e,n]).toString("base64"));fs.writeFileSync(d+"/key",k.privateKey.export({type:"pkcs8",format:"pem"}));'''
SIGN = r'''const c=require("crypto"),fs=require("fs");process.stdout.write(c.sign("sha256",fs.readFileSync(process.argv[2]),fs.readFileSync(process.argv[1])).toString("base64"))'''
subprocess.run([node, '-e', JS, str(tmp)], check=True)
live = tmp / 'site'; live.mkdir()
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):      # 正式网站的 Cloudflare 会挡掉 Python 默认的名字
        if 'urllib' in self.headers.get('User-Agent', '').lower(): return self.send_error(403)
        super().do_GET()
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(live)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
def build(version, patch=None):
    files = {p.name: p.read_text('utf8') for p in src.glob('*.py')}
    d = files['distribution.py']
    d = re.sub(r"BASE = '.*?'", "BASE = 'http://127.0.0.1:%d/'" % srv.server_port, d, count=1)
    files['distribution.py'] = re.sub(r"PUBLIC_KEY = '.*?'", "PUBLIC_KEY = '%s'" % (tmp / 'blob').read_text(), d, count=1)
    files['__init__.py'] = re.sub(r'"version":\(\d+,\d+,\d+\)', '"version":(%s)' % version.replace('.', ','), files['__init__.py'], count=1)
    if patch: patch(files)
    z = tmp / ('PotatoKey-%s.zip' % version)
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as f:
        for n, b in files.items(): f.writestr('potato_motion/' + n, b)
    return z
def feed(version, z, spoil=False):
    d = tmp / ('feed-' + version + ('x' if spoil else '')); d.mkdir()
    b = z.read_bytes()
    data = json.dumps({'product': 'PotatoKey', 'version': version, 'file': z.name, 'size': len(b), 'sha256': hashlib.sha256(b).hexdigest(), 'notes': {'zh': '测试更新说明。', 'en': 'Test notes.'}}, ensure_ascii=False)
    (tmp / 'data').write_bytes(data.encode('utf8'))
    s = subprocess.run([node, '-e', SIGN, str(tmp / 'key'), str(tmp / 'data')], check=True, capture_output=True, text=True).stdout
    (d / 'latest.json').write_text(json.dumps({'data': data, 'signature': s}, ensure_ascii=False), 'utf8')
    if spoil: b = b[:-40] + bytes(40)      # 大小一样、内容被改
    (d / z.name).write_bytes(b)
    return d
def bad(files): files['__init__.py'] += "\n_reg=register\ndef register():\n    _reg()\n    raise RuntimeError('broken release')\n"
a = build('2.5.47')
seed = 'MotionQA/online-seed-%d.zip' % os.getpid(); shutil.copy2(a, out / seed)
b48, b49 = build('2.5.48'), build('2.5.49', bad)
cfg = {'live': str(live), 'spoiled': str(feed('2.5.48', b48, True)), 'good': str(feed('2.5.48', b48)), 'broken': str(feed('2.5.49', b49))}
env = dict(os.environ, PK_TEST_ZIP=seed, PK_ONLINE=json.dumps(cfg), PYTHONUTF8='1', NO_PROXY='127.0.0.1')
shutil.copy2(here / 'online_ui.py', qa / (tag + '.py'))
try:
    r = subprocess.run([sys.executable, str(qa / 'run346.py'), tag, tag, 'exit'], env=env, capture_output=True, text=True, encoding='utf8', timeout=170)
    log = (qa / ('pk346_' + tag) / 'ui' / (tag + '.txt'))
    text = log.read_text('utf8') if log.exists() else r.stdout + r.stderr
    print(text)
    for p in log.parent.glob('*.png'): shutil.copy2(p, Path(sys.argv[1] if len(sys.argv) > 1 else tmp) / p.name)
finally:
    srv.shutdown(); (qa / (tag + '.py')).unlink(); (out / seed).unlink(); shutil.rmtree(tmp, ignore_errors=True)
sys.exit(0 if '全部通过' in text else 1)
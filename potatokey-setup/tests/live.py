"""走正式网站的在线更新测试：把已发布的包版本号改低一号，放进隔离的 Blender，从真实地址更新回来。
python live.py [截图文件夹]"""
from pathlib import Path
import json, os, re, shutil, subprocess, sys, urllib.request, zipfile
here = Path(__file__).resolve().parent
out = here.parents[2] / '测试与打包产物'
qa = out / 'MotionQA'
feed = out / '发布到网站' / 'potatokey'
def get(f): return urllib.request.urlopen(urllib.request.Request('https://potatomotion.cn/potatokey/' + f, headers={'User-Agent': 'PotatoKey'}), timeout=30).read()
want = json.loads(json.loads(get('latest.json'))['data'])['version']      # 网站上现在的版本
local = json.loads(json.loads((feed / 'latest.json').read_text('utf8'))['data'])['version']      # 用这一版的更新代码去更新
print('网站', want, '| 更新代码', local)
online = out / ('MotionQA/live-want-%d.zip' % os.getpid()); online.write_bytes(get('PotatoKey-%s.zip' % want))
a, b, c = map(int, want.split('.'))
tag = 'live' + str(os.getpid())
seed = 'MotionQA/live-seed-%d.zip' % os.getpid()
with zipfile.ZipFile(feed / ('PotatoKey-%s.zip' % local)) as z, zipfile.ZipFile(out / seed, 'w', zipfile.ZIP_DEFLATED) as f:
    for n in z.namelist():
        body = z.read(n).decode('utf8')
        if n.endswith('/__init__.py'):
            body, hit = re.subn(r'"version":\(\d+,\d+,\d+\)', '"version":(%d,%d,%d)' % (a, b, c - 1), body, count=1); assert hit
        f.writestr(n, body)
env = dict(os.environ, PK_TEST_ZIP=seed, PK_WANT=want, PK_FEED=str(online), PYTHONUTF8='1')
shutil.copy2(here / 'live_ui.py', qa / (tag + '.py'))
try:
    r = subprocess.run([sys.executable, str(qa / 'run346.py'), tag, tag, 'exit'], env=env, capture_output=True, text=True, encoding='utf8', timeout=170)
    log = qa / ('pk346_' + tag) / 'ui' / (tag + '.txt')
    text = log.read_text('utf8') if log.exists() else r.stdout + r.stderr
    print(text)
    if len(sys.argv) > 1:
        for p in log.parent.glob('*.png'): shutil.copy2(p, Path(sys.argv[1]) / p.name)
finally:
    (qa / (tag + '.py')).unlink(); (out / seed).unlink(); online.unlink()
sys.exit(0 if '全部通过' in text else 1)
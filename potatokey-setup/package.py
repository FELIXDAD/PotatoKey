"""Build a Blender ZIP, sign its feed and compile the offline Windows installer."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import sys,ast,os,tempfile,hashlib,shutil,subprocess
here=Path(__file__).resolve().parent
src=here.parent/'potato_motion'
out=here.parent/'dist'
site=out/'发布到网站/potatokey'
setup=out/'安装程序'
setup.mkdir(parents=True,exist_ok=True)
site.mkdir(parents=True,exist_ok=True)
info=ast.literal_eval(ast.parse((src/'__init__.py').read_bytes()).body[0].value)
version='.'.join(map(str,info['version']))
name='PotatoKey-'+version+'.zip'
node=shutil.which('node') or str(Path.home()/'.surehand/node/node.exe')
payload=out/name
files={p.name:p.read_bytes() for p in sorted(src.glob('*.py'))}
for f,b in files.items():compile(b,f,'exec')
with ZipFile(payload,'w',ZIP_DEFLATED,compresslevel=9) as z:
    for f,b in files.items():z.writestr('potato_motion/'+f,b)
with ZipFile(payload) as z:assert z.testzip() is None
# Signing needs your own key: see README.
if '--sign' in sys.argv:subprocess.run([node,here/'sign.cjs','sign',payload,version,site,
    '图层列表和 Blender 右上角的大纲完全同步：集合、编组、顺序、名称和颜色都一致，在时间线里拖动也会改到大纲。分组可以整组显示、独显、锁定，也能新建、解散或只看这一个。分组可以转为合成，随时还原。绑了父级的图层可以直接预合成。图层多时右侧有滚动条。滚轮改成和 AE 一样：直接滚翻图层，Alt 缩放时间，Shift 左右移动，按住中键可上下左右拖动。展开箭头跟着层级走。带缓动的关键帧显示为沙漏，新打的关键帧默认匀速。Ctrl 单击关键帧在匀速、缓动、平滑之间切换。改帧率时可以保持动画时长，和 AE 一样；右键时间线空白处可打开合成设置。按住 Shift 拖手柄会吸附水平、垂直和每 5° 的角度。按住 Ctrl 拖手柄，这一段两头一起动，数值曲线是镜像，速度曲线左右对称。调完曲线后画面自动适配，数值和速度一样。空间路径的点和关键帧一一对应，也可以拆成 X、Y、Z 三条，运动基本不变。双击合成图层的图标或时间条直接进入，双击名字改名。时间线里可以直接粘贴 PotatoDrop 复制的内容。修复左侧图层栏有时多出一条播放头。',
    'Shift snaps curve handles to round angles. Ctrl moves both ends of a segment together. Graphs refit after an edit. Path points match their keys. Separate a path into X, Y and Z. Double-click a comp icon to open it, its name to rename. Paste PotatoDrop artwork in the timeline. Change the frame rate and keep the animation timing, as in After Effects. Right-click empty timeline space for composition settings. The layer list matches the Outliner. Show, solo, lock or focus whole groups, or turn one into a composition and back. The wheel scrolls layers, Alt zooms time, Shift moves sideways, middle-drag pans. New keys are linear.'],check=True)
digest=hashlib.sha256(payload.read_bytes()).hexdigest()
print(name,digest)
if '--zip-only' in sys.argv:sys.exit(0)
net=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319'
refs=['System','System.Core','System.Xaml','System.Xml','System.IO.Compression','System.IO.Compression.FileSystem','WPF/WindowsBase','WPF/PresentationCore','WPF/PresentationFramework']
with tempfile.TemporaryDirectory() as folder:
    tmp=Path(folder)
    release=tmp/'Version.cs'
    release.write_text(f'''[assembly: System.Reflection.AssemblyVersion("{version}.0")]
[assembly: System.Reflection.AssemblyFileVersion("{version}.0")]
[assembly: System.Reflection.AssemblyProduct("PotatoKey")]
[assembly: System.Reflection.AssemblyCompany("Potato Studio")]
static class Release {{public const string Version="{version}", Hash="{digest}";}}''','utf8')
    exe=setup/'PotatoKey-Setup.exe'
    base=[net/'csc.exe','/nologo','/noconfig','/target:winexe','/platform:x64','/optimize+','/utf8output','/codepage:65001',
        '/out:'+str(exe),'/win32icon:'+str(here/'art/key.ico'),'/win32manifest:'+str(here/'app.manifest'),
        '/resource:'+str(payload)+',payload.zip',*['/resource:'+str(p)+','+p.name for p in sorted((here/'art/png').glob('*.png'))],
        *['/r:'+str(net/(r+'.dll')) for r in refs],release,here/'Core.cs',here/'Setup.cs']
    subprocess.run(base,check=True)
    # 同一套代码加上测试入口，只用来测试
    qa=setup/'测试';qa.mkdir(exist_ok=True)
    args=[('/out:'+str(qa/'PotatoKey-Harness.exe')) if str(a).startswith('/out:') else '/target:exe' if a=='/target:winexe' else a for a in base]
    subprocess.run([*args,'/main:Harness','/r:'+str(net/'WPF/UIAutomationTypes.dll'),here/'tests/Harness.cs'],check=True)
    shutil.copy2(exe,site/exe.name)
    print(exe,hashlib.sha256(exe.read_bytes()).hexdigest())

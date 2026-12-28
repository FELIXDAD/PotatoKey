exec(compile((U.parents[2]/'Claude审核_1222/ui/lib.py').read_text('utf-8-sig'),'lib','exec'),globals())
import sys,os,shutil,time
def main():
    global m
    from pathlib import Path
    cfg=json.loads(os.environ['PK_ONLINE'])
    def site(name):
        for f in Path(cfg['live']).iterdir():f.unlink()
        for f in Path(cfg[name]).iterdir():shutil.copy2(f,cfg['live'])
    def up():return sys.modules['potato_motion'].updates
    def until(ok,sec=40):
        end=time.monotonic()+sec
        while not ok():
            if time.monotonic()>end:raise AssertionError('等太久：'+up().status)
            yield
    def idle():return not up().job and not up().pending
    def release(**k):
        with bpy.context.temp_override(window=w,area=tl(),region=win(tl())):return bpy.ops.pm.release('EXEC_DEFAULT',**k)
    old=m
    assert U.parent in up().ROOT.parents,'不在沙盒里'
    scene();yield;start();yield from wait(6);r=m.runner
    yield from click(L('A'));yield from key('U');yield from click(dot('A',41,'location'))
    mark=r.marked.copy();assert mark
    r.length=72;r.left=-4
    prefs=lambda:bpy.context.preferences.addons['potato_motion'].preferences
    prefs().row_height=26;prefs().language='EN';prefs().language='ZH'
    with bpy.context.temp_override(window=w,area=tl(),region=win(tl())):
        ob('C').location.x=77;bpy.ops.ed.undo_push(message='test')
    # 1 第一次要先问能不能联网
    bpy.context.preferences.system.use_online_access=False
    assert not bpy.app.online_access
    up().start(False,True);assert not up().job;log('对 没允许联网时不会偷偷联网')
    with bpy.context.temp_override(window=w,area=tl(),region=win(tl())):bpy.ops.pm.release('INVOKE_DEFAULT')
    yield from wait(4);shot('更新1_询问联网');yield
    raw('MOUSEMOVE','NOTHING',5,5);yield;raw('ESC','PRESS',5,5);raw('ESC','RELEASE',5,5);yield from wait(4)
    assert not bpy.app.online_access;log('对 取消后保持不联网')
    # 2 查到新版
    site('spoiled');release(allow=True);assert bpy.app.online_access;yield from until(idle)
    assert up().available and up().available['version']=='2.5.48',up().status;log('对 允许后查到新版本')
    raw('ESC','PRESS',5,5);raw('ESC','RELEASE',5,5);yield from wait(4);shot('更新2_顶栏按钮')
    # 3 包被改过
    release(apply=True);yield from until(idle);yield
    assert m.bl_info['version']==(2,5,47) and sys.modules['potato_motion'] is old and m.runner,up().status
    log('对 下载的包被改过就不装 |',up().status)
    raw('ESC','PRESS',5,5);raw('ESC','RELEASE',5,5);yield from wait(4)
    # 4 播放中不打断
    site('good')
    with bpy.context.temp_override(window=w,area=tl(),region=win(tl())):bpy.ops.screen.animation_play()
    yield from wait(3)
    try:res=release(apply=True)
    except RuntimeError:res={'CANCELLED'}
    assert res=={'CANCELLED'} and not up().job;log('对 播放中不会更新')
    with bpy.context.temp_override(window=w,area=tl(),region=win(tl())):bpy.ops.screen.animation_cancel()
    yield from wait(3)
    # 5 正常更新
    began=time.monotonic();release(apply=True);yield from until(lambda:sys.modules['potato_motion'] is not old and idle());yield from wait(8)
    m=sys.modules['potato_motion'];r=m.runner
    eq(m.bl_info['version'],(2,5,48));assert r and r.handle
    log('对 不关 Blender 更新到 2.5.48，用时 %.1f 秒'%(time.monotonic()-began))
    eq(r.marked,mark);eq((r.left,r.length),(-4,72));eq(ob('C').location.x,77);eq(prefs().row_height,26)
    log('对 选中的关键帧、缩放位置、没保存的改动、插件设置都在')
    shot('更新3_更新后')
    yield from undo();assert ob('C').location.x!=77
    yield from key('Z',ctrl=True,shift=True);eq(ob('C').location.x,77);log('对 更新后撤销和重做正常')
    r=m.runner;before=keys('A','location');yield from click(dot('A',41,'location'));p=dot('A',41,'location');yield from drag(p,(p[0]+px(10),p[1]))
    assert keys('A','location')!=before,'拖不动关键帧';log('对 更新后关键帧能拖 |',before,keys('A','location'));yield from undo()
    # 6 新版本身是坏的
    site('broken');release();yield from until(idle)
    eq(up().available['version'],'2.5.49');raw('ESC','PRESS',5,5);raw('ESC','RELEASE',5,5);yield from wait(4)
    last=sys.modules['potato_motion'];release(apply=True);yield from until(lambda:sys.modules['potato_motion'] is not last and idle());yield from wait(8)
    m=sys.modules['potato_motion'];eq(m.bl_info['version'],(2,5,48));assert m.runner and m.runner.handle
    assert '2,5,48' in (up().ROOT/'__init__.py').read_text('utf8').splitlines()[0]
    yield from click(L('A'));log('对 坏版本装不上会自动退回，时间线照常能用 |',up().status)
    # 7 没网
    for f in Path(cfg['live']).iterdir():f.unlink()
    release();yield from until(idle);assert '失败' in up().status and m.runner;log('对 网站连不上时只提示 |',up().status)
    log('全部通过')
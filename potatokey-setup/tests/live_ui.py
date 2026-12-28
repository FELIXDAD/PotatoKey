exec(compile((U.parents[2]/'Claude审核_1222/ui/lib.py').read_text('utf-8-sig'),'lib','exec'),globals())
import sys,os,time,zipfile
def main():
    global m
    want=tuple(map(int,os.environ['PK_WANT'].split('.')))
    def up():return sys.modules['potato_motion'].updates
    def until(ok,sec=70):
        end=time.monotonic()+sec
        while not ok():
            if time.monotonic()>end:raise AssertionError('等太久：'+up().status)
            yield
    def idle():return not up().job and not up().pending
    def release(**k):
        with bpy.context.temp_override(window=w,area=tl(),region=win(tl())):return bpy.ops.pm.release('EXEC_DEFAULT',**k)
    old=m
    assert U.parent in up().ROOT.parents,'不在沙盒里'
    eq(up().feed.BASE,'https://potatomotion.cn/potatokey/');assert m.bl_info['version']<want
    scene();yield;start();yield from wait(6)
    yield from click(L('A'));yield from key('U');yield from click(dot('A',41,'location'));mark=m.runner.marked.copy();assert mark
    with bpy.context.temp_override(window=w,area=tl(),region=win(tl())):
        ob('C').location.x=77;bpy.ops.ed.undo_push(message='test')
    t=time.monotonic();release(allow=True);yield from until(idle)
    assert up().available,up().status
    eq(up().available['version'],os.environ['PK_WANT']);log('对 从正式网站查到',os.environ['PK_WANT'],'用时 %.1f 秒'%(time.monotonic()-t))
    raw('ESC','PRESS',5,5);raw('ESC','RELEASE',5,5);yield from wait(4)
    t=time.monotonic();release(apply=True);yield from until(lambda:idle())
    assert sys.modules['potato_motion'] is not old,up().status
    log('对 从正式网站下载并更新，用时 %.1f 秒'%(time.monotonic()-t));yield from wait(8)
    m=sys.modules['potato_motion'];eq(m.bl_info['version'],want);assert m.runner and m.runner.handle
    eq(m.runner.marked,mark);eq(ob('C').location.x,77);log('对 时间线、选中的关键帧、没保存的改动都在')
    with zipfile.ZipFile(os.environ['PK_FEED']) as z:
        for n in z.namelist():eq((up().ROOT/n.split('/')[1]).read_bytes(),z.read(n))
    log('对 装好的文件和发布包逐个一致')
    release();yield from until(idle);eq(up().available,None);assert '最新' in up().status,'更新后的版本自己连不上网站：'+up().status;log('对 再查一次 |',up().status)
    log('全部通过')
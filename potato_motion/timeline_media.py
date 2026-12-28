"""Non-destructive motion paths and visible-range VSE envelopes."""
import bpy
import math
from collections import OrderedDict
from . import language

class PM_Follow(bpy.types.Operator):
    bl_idname='pm.follow'
    bl_label='沿路径运动'
    bl_options={'UNDO','INTERNAL'}
    path:bpy.props.StringProperty()
    start:bpy.props.IntProperty(options={'SKIP_SAVE'})
    duration:bpy.props.IntProperty(default=60,min=1,options={'SKIP_SAVE'})
    reverse:bpy.props.BoolProperty(options={'SKIP_SAVE'})
    orient:bpy.props.BoolProperty(options={'SKIP_SAVE'})

    def invoke(self,ctx,event):
        self.start=ctx.scene.frame_current
        return ctx.window_manager.invoke_props_dialog(self,width=260,title=language.native('沿路径运动'))
    def draw(self,ctx):
        for key,label in [('start','开始帧'),('duration','持续帧数'),('reverse','反向运动'),('orient','跟随切线')]:
            self.layout.prop(self,key,text=language.native(label))
    def execute(self,ctx):
        from . import runner
        path=ctx.scene.objects.get(self.path)
        if not path or path.type!='CURVE' or not path.data.splines:return {'CANCELLED'}
        layers=runner.targets(ctx,path.name,True) if runner else [o.name for o in ctx.selected_objects]
        targets=[ctx.scene.objects[n] for n in layers if n!=path.name]
        if not targets or any(o.pm_lock or not o.is_editable or path in o.children_recursive
                or any(getattr(getattr(con,'target',None),'get',lambda *_:False)('_pm_rail') for con in o.constraints)
                for o in targets):
            self.report({'WARNING'},'请同时选择路径和未绑定的可编辑图层')
            return {'CANCELLED'}
        if not path.data.use_path:
            if not path.data.is_editable or path.data.users>1:return {'CANCELLED'}
            path.data.use_path=True
        rail=bpy.data.objects.new('PM · '+path.name,None)
        rail['_pm_rail']=True
        rail.empty_display_size=.15
        ctx.scene.collection.objects.link(rail)
        created=[]
        try:
            follow=rail.constraints.new('FOLLOW_PATH')
            follow.target=path
            follow.use_fixed_location=True
            follow.use_curve_follow=self.orient
            follow.forward_axis='FORWARD_X'
            follow.up_axis='UP_Z'
            for t,v in ((self.start,0.),(self.start+self.duration,1.)):
                follow.offset_factor=1-v if self.reverse else v
                if not follow.keyframe_insert('offset_factor',frame=t):raise ValueError('插帧失败')
            from . import curves
            for fc in curves(rail):
                for k in fc.keyframe_points:k.interpolation='LINEAR'
            for ob in targets:
                for kind in (('COPY_LOCATION','COPY_ROTATION') if self.orient else ('COPY_LOCATION',)):
                    con=ob.constraints.new(kind)
                    created.append((ob,con))
                    con.name='PM · '+path.name
                    con.target=rail
            ctx.scene.frame_set(ctx.scene.frame_current,subframe=ctx.scene.frame_subframe)
        except Exception:
            for ob,con in created:ob.constraints.remove(con)
            bpy.data.objects.remove(rail,do_unlink=True)
            raise
        if runner:
            runner.opened.add(rail.name)
            runner.redraw_views()
        return {'FINISHED'}

def detach(ctx,names):
    rails=set()
    for name in names:
        ob=ctx.scene.objects[name]
        if ob.pm_lock or not ob.is_editable:continue
        for con in list(ob.constraints):
            target=getattr(con,'target',None)
            if target and target.get('_pm_rail') and con.name.startswith('PM · '):
                rails.add(target)
                ob.constraints.remove(con)
    for rail in rails:
        if rail.users==1 and not rail.children and len(rail.constraints)==1 and rail.constraints[0].type=='FOLLOW_PATH':
            bpy.data.objects.remove(rail,do_unlink=True)
    if rails:bpy.ops.ed.undo_push(message='PotatoKey · 解除沿路径运动')

cache=OrderedDict()
queue=OrderedDict()
HZ=200
SECONDS=10

def clear():
    if bpy.app.timers.is_registered(decode):bpy.app.timers.unregister(decode)
    cache.clear()
    queue.clear()

def decode():
    import numpy as np
    from . import runner
    if not runner or not queue:
        queue.clear()
        return None
    key,_=queue.popitem(last=False)
    uid,filename,chunk=key
    sound=next((a for a in bpy.data.sounds if a.session_uid==uid and a.filepath==filename),None)
    if sound:
        try:
            import aud
            src=sound.factory or aud.Sound(bpy.path.abspath(filename,library=sound.library))
            rate=src.specs[0]
            data=src.limit(chunk*SECONDS,(chunk+1)*SECONDS).data()
            peak=np.abs(data).reshape(len(data),-1).max(axis=1)
            starts=np.arange(0,len(peak),rate/HZ).astype(int)
            cache[key]=np.maximum.reduceat(peak,starts)
        except (AttributeError,ValueError,RuntimeError,TypeError,IndexError,aud.error):
            cache[key]=()
        if len(cache)>512:cache.popitem(last=False)
        runner.area.tag_redraw()
    return .015 if queue else None

def strips(scene):
    editor=scene.sequence_editor
    return [st for st in editor.strips if st.type=='SOUND' and st.sound and not st.mute
            and not editor.channels[st.channel-1].mute] if editor else []

def waveform(sounds,fps,left,length,L,R,y,unit):
    import numpy as np
    width=max(1,int((R-L)*unit/2))
    peaks=np.zeros(width)
    queue.clear()
    for st in sounds:
        start=max(left,st.frame_final_start)
        end=min(left+length,st.frame_final_end)
        if end<=start:continue
        origin=st.frame_start+getattr(st,'sound_offset',0)*fps
        a=max(0,(start-origin)/fps)
        b=max(0,(end-origin)/fps)
        for chunk in range(int(a//SECONDS),math.ceil(b/SECONDS)):
            key=(st.sound.session_uid,st.sound.filepath,chunk)
            if key not in cache:
                if len(queue)<64:queue[key]=None
                continue
            env=cache[key]
            if not len(env):continue
            t=chunk*SECONDS
            i=max(0,int((a-t)*HZ))
            j=min(len(env),math.ceil((b-t)*HZ))
            if j<=i:continue
            if width*fps>length*HZ:
                lo=max(0,math.ceil((start-left)*width/length))
                hi=min(width,math.ceil((end-left)*width/length))
                pixels=np.arange(lo,hi)
                ix=np.floor(((left+pixels*length/width-origin)/fps-t)*HZ).astype(int)
                ok=(ix>=i)&(ix<j)
                peaks[pixels[ok]]=np.maximum(peaks[pixels[ok]],env[ix[ok]]*st.volume)
                continue
            frames=origin+(t+np.arange(i,j)/HZ)*fps
            pixels=np.clip(((frames-left)*width/length).astype(int),0,width-1)
            np.maximum.at(peaks,pixels,env[i:j]*st.volume)
    if queue and not bpy.app.timers.is_registered(decode):bpy.app.timers.register(decode,first_interval=.01)
    coords=[]
    for i in np.flatnonzero(peaks):
        x=(L+(i+.5)*(R-L)/width)*unit
        h=min(1,peaks[i])*10
        coords.extend(((x,(y-h)*unit),(x,(y+h)*unit)))
    return coords

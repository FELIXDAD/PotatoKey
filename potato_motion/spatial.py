"""Editable spatial Beziers. Native driver FCurves map progress to local XYZ."""
import math
import bpy
import gpu
from mathutils import Vector
from gpu_extras.batch import batch_for_shader
from bpy_extras import view3d_utils as view
from . import language

PROGRESS='_pm_distance'
PATH='["_pm_distance"]'
BACKUP='["_pm_original_position"]'
MODE='_pm_tangents'
HIDE='_pm_hide_path'
ORIENT='_pm_orient'
ROT='delta_rotation_euler'
QROT='delta_rotation_quaternion'
BASE='_pm_original_delta'
handle=None
drag=None
picked=None

def owned(fc):
    return fc.data_path in ('location','delta_location',ROT,QROT) and MODE in fc.id_data and any(
        v.name=='pm_progress' and v.targets[0].data_path==PATH for v in fc.driver.variables)

def tracks(o,path):
    from . import curves
    return sorted((f for f in curves(o) if f.data_path==path),key=lambda f:f.array_index)

def mapping(o,path='location'):
    if not o.animation_data:return []
    if path=='location' and BASE in o:path='delta_location'
    return sorted((f for f in o.animation_data.drivers if f.data_path==path and owned(f)),key=lambda f:f.array_index)

def driver(o,path,i):
    f=o.driver_add(path,i)
    for mod in list(f.modifiers):f.modifiers.remove(mod)
    f.driver.type='AVERAGE'
    v=f.driver.variables.new()
    v.name='pm_progress'
    v.type='SINGLE_PROP'
    v.targets[0].id=o
    v.targets[0].data_path=PATH
    return f

def fill(f,values,kind='LINEAR'):
    f.keyframe_points.clear()
    f.keyframe_points.add(len(values))
    for k,xy in zip(f.keyframe_points,values):
        k.co=xy
        k.interpolation=kind
    f.update()

def controls(fs):
    return [[Vector([getattr(f.keyframe_points[i],attr).y for f in fs])
             for attr in ('co','handle_left','handle_right')] for i in range(len(fs[0].keyframe_points))]

def write(fs,rows):
    for axis,f in enumerate(fs):
        for i,(k,(p,l,r)) in enumerate(zip(f.keyframe_points,rows)):
            k.handle_left_type=k.handle_right_type='FREE'
            k.co=(i,p[axis])
            k.handle_left=(i-1/3,l[axis])
            k.handle_right=(i+1/3,r[axis])
        f.update()

def sample(fs,t):
    return Vector([f.evaluate(t) for f in fs])

def lookup(o):
    """Distance correction PotatoDrop adds to AE paths: progress -> offset."""
    for f in mapping(o):
        for v in f.driver.variables:
            if v.name!='relay_distance':continue
            target=v.targets[0]
            ad=target.id.animation_data if target.id else None
            return ad.drivers.find(target.data_path) if ad else None

def travelled(o):
    """Progress along the path the drivers really evaluate, not just the clock."""
    f=lookup(o)
    return (lambda u:u+f.evaluate(u)) if f else float

def orientation_limit(o):
    from . import curves
    if o.get(ORIENT):return ''
    if o.rotation_mode=='AXIS_ANGLE':return '轴角模式不支持自动朝向'
    if any(o.lock_rotation) or (o.rotation_mode=='QUATERNION' and o.lock_rotation_w):
        return '旋转已锁定'
    if o.constraints:return '请先处理旋转约束'
    if any(f.data_path.startswith(('rotation_', 'delta_rotation_')) and f.keyframe_points for f in curves(o)):
        return '已有旋转动画，请先移除或烘焙'
    if any('rotation' in f.data_path for f in o.animation_data.drivers):return '旋转由驱动控制'
    if (tuple(o.delta_rotation_quaternion)!=(1.,0.,0.,0.) if o.rotation_mode=='QUATERNION'
            else any(o.delta_rotation_euler)):return '增量旋转已占用'
    if len(mapping(o))!=3:return '运动路径不完整'
    return ''

def orient(o,fs):
    # Apply the tangent in the original local frame. A 90° AE plane keeps
    # its own up axis, and removing the delta restores the untouched base.
    quat=o.rotation_mode=='QUATERNION'
    path=QROT if quat else ROT
    base=o.rotation_quaternion.normalized() if quat else o.rotation_euler.to_quaternion()
    inv=base.inverted()
    angles=[]
    where=travelled(o)
    end=len(fs[0].keyframe_points)-1
    for j in range(32*end+1):
        t=where(j/32)
        tangent=sample(fs,min(end,t+.001))-sample(fs,max(0,t-.001))
        if tangent.length_squared<1e-16 and angles:
            angles.append(angles[-1])
            continue
        q=base @ (inv @ tangent).to_track_quat('X','Z') @ inv
        if quat:
            if angles:q.make_compatible(angles[-1])
            angles.append(q)
        else:
            angles.append(q.to_euler(o.rotation_mode,angles[-1]) if angles else q.to_euler(o.rotation_mode))
    axes=mapping(o,path)
    created=[]
    try:
        if not axes:
            for i in range(len(angles[0])):
                created.append(driver(o,path,i))
            axes=created
        for i,f in enumerate(axes):fill(f,[(j/32,a[i]) for j,a in enumerate(angles)])
    except Exception:
        for f in created:o.driver_remove(path,f.array_index)
        raise

def sync_camera_gizmo(o):
    # Redrawing alone leaves the native lens gizmo at its pre-edit transform.
    # Re-emit the viewport notifier without changing the user's visibility.
    if not o or o.type!='CAMERA':return
    for window in bpy.context.window_manager.windows:
        if window.view_layer.objects.active!=o:continue
        for area in window.screen.areas:
            if area.type!='VIEW_3D':continue
            space=area.spaces.active
            if space.show_gizmo and space.show_gizmo_context and space.show_gizmo_camera_lens:
                space.show_gizmo_camera_lens=True

def refresh(o):
    o.update_tag()
    if o.animation_data and o.animation_data.action:o.animation_data.action.update_tag()
    bpy.context.view_layer.update()
    sync_camera_gizmo(o)
    for a in bpy.context.screen.areas if bpy.context.screen else ():
        if a.type in {'VIEW_3D','DOPESHEET_EDITOR'}:a.tag_redraw()

def unlock(o):
    # Blender composes location + delta_location before applying the parent.
    # Reserve the delta for path evaluation and leave native G/autokey free.
    from . import guard
    guard(o)
    if BASE in o:return
    fs=mapping(o)
    if len(fs)!=3 or tracks(o,'location') or tracks(o,'delta_location') or any(
            f.data_path=='delta_location' for f in o.animation_data.drivers):
        raise ValueError('位置通道已被占用')
    old=o.location.copy()
    delta=o.delta_location.copy()
    ad=o.animation_data
    bag=next(strip.channelbag(ad.action_slot) for layer in ad.action.layers for strip in layer.strips
             if strip.channelbag(ad.action_slot))
    added=[]
    try:
        o[BASE]=list(delta)
        for f in fs:f.data_path='delta_location'
        o.location=delta
        # Support Only Insert Available without adding any pose keys.
        for i in range(3):added.append(bag.fcurves.new('location',index=i))
        refresh(o)
    except Exception:
        for f in added:bag.fcurves.remove(f)
        for f in fs:f.data_path='location'
        if BASE in o:del o[BASE]
        o.location=old
        o.delta_location=delta
        refresh(o)
        raise

def enable(o):
    from . import guard
    guard(o)
    src=tracks(o,'location')
    # A single keyed component holds its value across the other axes' keys.
    # Keep it in the backup, but never use it as the timing reference.
    timed=[f for f in src if len(f.keyframe_points)>=2]
    if not timed:raise ValueError('请先设置至少两个位置关键帧')
    if o.parent and o.parent_type!='OBJECT':raise ValueError('当前仅支持普通物体父级')
    if any(key in o for key in (PROGRESS,MODE,HIDE,ORIENT,BASE,'_pm_original_position')) or o.constraints:
        raise ValueError('请先处理已有约束或运动路径')
    if any(f.data_path in ('location','delta_location') for f in o.animation_data.drivers) or tracks(o,'delta_location'):
        raise ValueError('位置已有驱动或增量动画')
    if any(f.mute or (f.group and (f.group.mute or f.group.lock)) for f in src):
        raise ValueError('请先解除位置曲线或通道组的静音和锁定')
    times=[k.co.x for k in timed[0].keyframe_points]
    if any([k.co.x for k in f.keyframe_points]!=times for f in timed[1:]):
        raise ValueError('请先对齐有多个关键帧的位置轴')
    points=[]
    for t in times:
        p=o.location.copy()
        for f in src:
            if f.keyframe_points:p[f.array_index]=f.evaluate(t)
        points.append(p)
    rows=[]
    for i,p in enumerate(points):
        before=p-points[i-1] if i else points[1]-p
        after=points[i+1]-p if i+1<len(points) else before
        rows.append([p,p-before/3,p+after/3])
    segments=[]
    for i in range(len(times)-1):
        axis=max(timed,key=lambda f:abs(points[i+1][f.array_index]-points[i][f.array_index]))
        a,b=axis.keyframe_points[i:i+2]
        dy=b.co.y-a.co.y
        if a.interpolation not in {'BEZIER','LINEAR','CONSTANT'}:raise ValueError('位置仅支持贝塞尔、线性和常量插值')
        def mapped(h):
            return (h.x,i+((h.y-a.co.y)/dy if abs(dy)>1e-8 else (h.x-a.co.x)/(b.co.x-a.co.x)))
        segments.append((a.interpolation,mapped(a.handle_right),mapped(b.handle_left)))
    o['_pm_original_position']=list(o.location)
    o[PROGRESS]=0.0
    o[MODE]='FREE'
    try:
        for f in src:f.data_path=BACKUP
        if not o.keyframe_insert(data_path=PATH,frame=times[0]):raise ValueError('无法创建进度通道')
        time=tracks(o,PATH)[0]
        fill(time,[(t,i) for i,t in enumerate(times)])
        for k in time.keyframe_points:k.handle_left_type=k.handle_right_type='FREE'
        for i,(kind,right,left) in enumerate(segments):
            a,b=time.keyframe_points[i:i+2]
            a.interpolation=kind
            a.handle_right=right
            b.handle_left=left
        time.update()
        fs=[driver(o,'location',i) for i in range(3)]
        for f in fs:fill(f,list(enumerate([0.]*len(rows))),'BEZIER')
        write(fs,rows)
        unlock(o)
    except Exception:
        restore(o)
        raise

def unorient(o):
    for path,identity in ((ROT,(0,0,0)),(QROT,(1,0,0,0))):
        axes=mapping(o,path)
        for f in axes:o.driver_remove(path,f.array_index)
        if axes:setattr(o,path,identity)
    if o.get(ORIENT):
        del o[ORIENT]

def restore(o,bake=False):
    ad=o.animation_data
    if not ad or not ad.action or not tracks(o,BACKUP):raise ValueError('找不到原始位置动画')
    data={}
    free=BASE in o
    if bake:
        timing=tracks(o,PATH)
        fs=mapping(o)
        if not timing or not timing[0].keyframe_points or len(fs)!=3:raise ValueError('运动路径不完整')
        offsets={f.array_index:f for f in tracks(o,'location') if f.keyframe_points and not f.mute} if free else {}
        where=travelled(o)
        times=sorted({k.co.x for f in [timing[0],*offsets.values()] for k in f.keyframe_points})
        frames=sorted(set(times).union(range(math.ceil(times[0]),math.floor(times[-1])+1)))
        for path,axes in [('location',fs),(ROT,mapping(o,ROT)),(QROT,mapping(o,QROT))]:
            for i,f in enumerate(axes):
                data[path,i]=[(t,f.evaluate((where if path=='location' else float)(timing[0].evaluate(t)))) for t in frames]
                if free and path=='location':
                    data[path,i]=[(t,v+(offsets[i].evaluate(t) if i in offsets else o.location[i])-o[BASE][i])
                                  for t,v in data[path,i]]
    for f in mapping(o):o.driver_remove(f.data_path,f.array_index)
    unorient(o)
    for layer in ad.action.layers:
        for strip in layer.strips:
            bag=strip.channelbag(ad.action_slot)
            if not bag:continue
            for f in list(bag.fcurves):
                if f.data_path==PATH or (free and f.data_path=='location'):bag.fcurves.remove(f)
            for f in bag.fcurves:
                if f.data_path==BACKUP:f.data_path='location'
    if free:
        o.delta_location=o[BASE][:]
        del o[BASE]
    o.location=o['_pm_original_position'][:]
    for key in (PROGRESS,MODE,HIDE,'_pm_original_position'):
        if key in o:del o[key]
    for (path,i),values in data.items():
        f=next((f for f in tracks(o,path) if f.array_index==i),None)
        if not f:
            o.keyframe_insert(data_path=path,index=i,frame=values[0][0])
            f=next(f for f in tracks(o,path) if f.array_index==i)
        fill(f,values)
    refresh(o)


def bezier_at(a,ha,hb,b,x):
    """Value of one keyed segment at time x, with Blender's handle shortening."""
    span=b[0]-a[0]
    l,r=ha[0]-a[0],b[0]-hb[0]
    fit=min(1.,span/(l+r)) if l+r>0 else 1.
    p1=(a[0]+l*fit,a[1]+(ha[1]-a[1])*fit)
    p2=(b[0]-r*fit,b[1]+(hb[1]-b[1])*fit)
    def cubic(t,i):
        s=1-t
        return s*s*s*a[i]+3*s*s*t*p1[i]+3*s*t*t*p2[i]+t*t*t*b[i]
    low,high=0.,1.
    for _ in range(40):
        mid=(low+high)/2
        if cubic(mid,0)<x:low=mid
        else:high=mid
    return cubic((low+high)/2,1)

def split_keys(o):
    """The path as ordinary X/Y/Z keys: same key times, extra ones only where a bend needs them.

    Returns times, [(point,left,right)] per time and one interpolation per segment."""
    time=tracks(o,PATH)
    fs=mapping(o)
    if not time or not time[0].keyframe_points or len(fs)!=3:raise ValueError('运动路径不完整')
    time=time[0]
    moved=offsets(o)
    base=Vector(o[BASE]) if BASE in o else Vector()
    rest=o.location.copy() if BASE in o else Vector()
    where=travelled(o)
    even=lookup(o) is None
    knots=controls(fs)
    keys=time.keyframe_points
    def value(t):
        p=sample_rows(knots,max(0.,min(len(knots)-1,where(time.evaluate(t)))))
        return p+Vector([moved[i].evaluate(t) if i in moved else rest[i] for i in range(3)])-base
    def slope(t,step):
        return (value(t+step)*4-value(t)*3-value(t+2*step))/(2*step)
    starts={k.co.x:j for j,k in enumerate(keys)}
    times=sorted({k.co.x for f in (time,*moved.values()) for k in f.keyframe_points})
    places={t:value(t) for t in times}
    size=max((max(places[t][i] for t in times)-min(places[t][i] for t in times) for i in range(3)),default=0.)
    result=[]    # (time,right handle,left handle of the next key,interpolation)
    def straight(j):
        a,b=knots[j],knots[j+1]
        d=b[0]-a[0]
        slack=1e-4*max(1e-6,d.length)
        return even and (a[2]-a[0]-d/3).length<slack and (b[0]-b[1]-d/3).length<slack
    def smooth(a,b):
        """One segment that leaves and arrives at the real speed."""
        third=(b-a)/3
        step=min(.02,(b-a)*.01)
        return (a+third,value(a)+slope(a,step)*third),(b-third,value(b)-slope(b,-step)*third)
    def error(a,b,h):
        worst=(0.,a)
        pa,pb=value(a),value(b)
        for n in range(1,24):
            t=a+(b-a)*n/24
            p=value(t)
            q=[bezier_at((a,pa[i]),(h[0][0],h[0][1][i]),(h[1][0],h[1][1][i]),(b,pb[i]),t) for i in range(3)]
            worst=max(worst,((p-Vector(q)).length,t))
        return worst
    def cut(a,b,h,limit):
        if h is None:h=smooth(a,b)
        off,at=error(a,b,h)
        if off>limit and b-a>=2:
            at=round(min(max(at,a+(b-a)*.25),b-(b-a)*.25))
            if a+.5<at<b-.5:
                cut(a,at,None,limit)
                cut(at,b,None,limit)
                return
        result.append((a,h[0],h[1],'BEZIER'))
    for a,b in zip(times,times[1:]):
        j=starts.get(a)
        whole=j is not None and j+1<len(keys) and keys[j+1].co.x==b and abs(keys[j].co.y-j)<1e-4 and abs(keys[j+1].co.y-j-1)<1e-4
        still=all(abs(f.evaluate(a+(b-a)*n/8)-f.evaluate(a))<1e-6 for f in moved.values() for n in range(1,9))
        handles=None
        if whole and still:
            ka,kb=keys[j],keys[j+1]
            kind=ka.interpolation
            pa,pb=places[a],places[b]
            third=(b-a)/3
            if kind=='CONSTANT' or (kind!='BEZIER' and straight(j)):
                d=(pb-pa)/3
                result.append((a,(a+third,pa+d),(b-third,pb-d),ka))
                continue
            if kind in {'BEZIER','LINEAR'} and even:
                u,v=(1/3,1/3) if kind=='LINEAR' else (ka.handle_right.y-ka.co.y,kb.co.y-kb.handle_left.y)
                l,r=(third,third) if kind=='LINEAR' else (ka.handle_right.x-a,b-kb.handle_left.x)
                handles=((a+l,pa+(knots[j][2]-knots[j][0])*3*u),(b-r,pb-(knots[j+1][0]-knots[j+1][1])*3*v))
        travel=max((value(a+(b-a)*n/12)-places[a]).length for n in range(1,13))
        cut(a,b,handles,max(1e-5,travel*.004,size*.0005))
    return times[-1],value,result

def separate(o):
    """Separate dimensions: the path becomes plain X/Y/Z position keys with the same motion."""
    from . import guard
    guard(o)
    ad=o.animation_data
    if not ad or not ad.action or MODE not in o:raise ValueError('运动路径不完整')
    if any(f.data_path in (PATH,'location') and not owned(f) for f in ad.drivers):raise ValueError('请先解除该通道的表达式')
    end,value,segments=split_keys(o)
    starts=[row[0] for row in segments]+[end]
    points=[value(t) for t in starts]
    time=tracks(o,PATH)[0]
    extend=time.extrapolation
    loops=[{p.identifier:getattr(m,p.identifier) for p in m.bl_rna.properties if not p.is_readonly}
           for m in time.modifiers if m.type=='CYCLES']
    looks=[]
    for *_,kind in segments:
        looks.append('BEZIER' if isinstance(kind,str) else
                     {name:getattr(kind,name) for name in ('interpolation','easing','back','amplitude','period')})
    turning=[]
    frames=sorted(set(starts).union(range(math.ceil(starts[0]),math.floor(end)+1)))
    for path in (ROT,QROT):
        for i,f in enumerate(mapping(o,path)):
            turning.append((path,i,[(t,f.evaluate(time.evaluate(t))) for t in frames]))
    table=lookup(o)
    node=table.id_data if table else None
    backup=tracks(o,BACKUP)
    if backup:restore(o)
    else:raise ValueError('找不到原始位置动画')
    for i in range(3):
        f=next((f for f in tracks(o,'location') if f.array_index==i),None)
        if not f:
            o.keyframe_insert('location',index=i,frame=starts[0])
            f=next(f for f in tracks(o,'location') if f.array_index==i)
        for m in list(f.modifiers):f.modifiers.remove(m)
        fill(f,[(t,p[i]) for t,p in zip(starts,points)],'BEZIER')
        keys=f.keyframe_points
        for k in keys:
            k.handle_left_type=k.handle_right_type='FREE'
            k.select_control_point=k.select_left_handle=k.select_right_handle=False
        # The outer handles have no segment; keep them short and level.
        reach=(starts[1]-starts[0])/3 if len(starts)>1 else 1
        keys[0].handle_left=(starts[0]-reach,points[0][i])
        keys[-1].handle_right=(end+reach,points[-1][i])
        for j,(_,right,left,_) in enumerate(segments):
            keys[j].handle_right=(right[0],right[1][i])
            keys[j+1].handle_left=(left[0],left[1][i])
            look=looks[j]
            if look!='BEZIER':
                for name,v in look.items():setattr(keys[j],name,v)
        for j in range(1,len(keys)-1):
            k=keys[j]
            a,b=k.co-k.handle_left,k.handle_right-k.co
            if a.x>1e-6 and b.x>1e-6 and looks[j-1]==looks[j]=='BEZIER' and abs(a.y/a.x-b.y/b.x)<=1e-3*max(1e-3,abs(a.y/a.x),abs(b.y/b.x)):
                k.handle_left_type=k.handle_right_type='ALIGNED'
        f.extrapolation=extend
        for row in loops:
            m=f.modifiers.new('CYCLES')
            for name,v in row.items():
                try:setattr(m,name,v)
                except (AttributeError,TypeError):pass
        f.update()
    for path,i,rows in turning:
        o.keyframe_insert(path,index=i,frame=rows[0][0])
        fill(next(f for f in tracks(o,path) if f.array_index==i),rows)
    if node and node.name.startswith('.Relay distance') and not node.users:bpy.data.node_groups.remove(node)
    refresh(o)

def target(ctx):
    from . import runner
    if not runner or ctx.mode!='OBJECT' or ctx.window!=runner.win:return None
    o=ctx.view_layer.objects.active
    if o and o.select_get() and MODE in o and not o.get(HIDE) and o.visible_get():return o

def basis(o):
    from mathutils import Matrix
    mat=o.parent.matrix_world @ o.matrix_parent_inverse if o.parent else Matrix.Identity(4)
    return mat @ Matrix.Translation(o.location if BASE in o else o.delta_location)

def offsets(o):
    if BASE not in o:return {}
    return {f.array_index:f for f in tracks(o,'location') if f.keyframe_points and not f.mute
            and not (f.group and f.group.mute)}

def offset_at(o,axes,t,base=None):
    delta=Vector()
    if base is None:base=o.location
    for i,f in axes.items():delta[i]=f.evaluate(t)-base[i]
    return delta

def node_offsets(o,axes,time,count):
    keys=time.keyframe_points
    return [offset_at(o,axes,keys[min(i,len(keys)-1)].co.x) for i in range(count)]

def project(reg,rv,mat,v):
    return view.location_3d_to_region_2d(reg,rv,mat@v)

def handles(rows):
    for i,row in enumerate(rows):
        for j in (0,1,2):
            if (i==0 and j==1) or (i==len(rows)-1 and j==2):continue
            yield i,j,row[j]

def sample_rows(rows,u):
    u=max(0,min(len(rows)-1,u))
    i=min(int(u),len(rows)-2)
    a,b=rows[i:i+2]
    t=u-i
    s=1-t
    return a[0]*(s**3)+a[2]*(3*s*s*t)+b[1]*(3*s*t*t)+b[0]*(t**3)

def choose(o,indices):
    global picked
    picked=(o.session_uid,bpy.context.scene.frame_current_final,len(mapping(o)[0].keyframe_points),frozenset(indices)) if indices else None
    for area in bpy.context.screen.areas:
        if area.type=='VIEW_3D':area.tag_redraw()

def selected(o,count):
    if picked and picked[:3]==(o.session_uid,bpy.context.scene.frame_current_final,count):
        return picked[3]
    return frozenset()

def boxed(state):
    a,b=state['start'],state['pos']
    inside={i for i,p in enumerate(state['points']) if p is not None and
            min(a.x,b.x)<=p.x<=max(a.x,b.x) and min(a.y,b.y)<=p.y<=max(a.y,b.y)}
    return state['keep']|inside

def draw():
    from . import anchors
    if anchors.state:
        anchors.draw()
        return
    from . import path_keys
    ctx=bpy.context
    o=target(ctx)
    if not o:return
    fs=mapping(o)
    timing=tracks(o,PATH)
    if len(fs)!=3 or not timing or not timing[0].keyframe_points:return
    reg,rv=ctx.region,ctx.region_data
    mat=basis(o)
    def pixel(v):return project(reg,rv,mat,v)
    rows=controls(fs)
    shader=gpu.shader.from_builtin('UNIFORM_COLOR')
    scale=ctx.preferences.system.ui_scale
    def emit(kind,points,color):
        if not points:return
        shader.bind()
        shader.uniform_float('color',color)
        batch_for_shader(shader,kind,{'pos':points}).draw(shader)
    def segments(points,col):
        emit('LINES',[v for a,b in zip(points,points[1:]) if a is not None and b is not None for v in (a,b)],col)
    def dots(points,r,col,square=False):
        verts=[]
        size=r*scale
        count=4 if square else 12
        ring=[Vector((math.cos(i*math.tau/count+math.pi/4),math.sin(i*math.tau/count+math.pi/4)))*size for i in range(count)]
        for pt in points:
            if pt is None:continue
            for i,v in enumerate(ring):verts.extend((pt,pt+ring[i-1],pt+v))
        emit('TRIS',verts,col)
    blue=(.23,.56,1,1)
    old=gpu.state.blend_get()
    gpu.state.blend_set('ALPHA')
    try:
        time=timing[0]
        axes=offsets(o)
        preview=path_keys.preview(o,time,rows)
        if preview:
            base,knots,progress=preview
            mat.translation+=mat.to_3x3()@(base-o.location)
            def point(u):return sample_rows(rows,u)
        else:
            base=o.location
            knots=[k.co.x for k in time.keyframe_points]
            where=travelled(o)
            def progress(t):return where(time.evaluate(t))
            def point(u):return sample(fs,u)
        times=knots+[k.co.x for f in axes.values() for k in f.keyframe_points]
        a,b=min(times),max(times)
        def at(t):return pixel(point(progress(t))+offset_at(o,axes,t,base))
        if axes:
            steps=min(3000,max(24*len(rows),math.ceil(b-a)))
            line=[at(a+(b-a)*j/steps) for j in range(steps+1)]
        else:line=[pixel(point(j/24)) for j in range((len(rows)-1)*24+1)]
        segments(line,(.22,.55,1,.55))
        dots([at(t) for t in range(math.ceil(a),math.floor(b)+1,max(1,math.ceil((b-a)/3000)))],1.55,(.65,.85,1,1))
        if axes:
            for i,row in enumerate(rows):
                d=offset_at(o,axes,knots[min(i,len(knots)-1)],base)
                for v in row:v+=d
        for i,j,p in handles(rows):
            if j:segments([pixel(rows[i][0]),pixel(p)],blue)
        for square in (False,True):
            pts=[pixel(p) for i,j,p in handles(rows) if (j==0)==square]
            dots(pts,6 if square else 4.5,(.04,.07,.14,1),square)
            dots(pts,5 if square else 3.5,blue,square)
        box=isinstance(drag,dict) and drag['uid']==o.session_uid and drag['reg']==reg
        active=boxed(drag) if box and drag['start'] is not None else selected(o,len(rows))
        if not preview:
            dots([pixel(row[0]) for i,row in enumerate(rows) if i in active],5,(1,.57,.08,1),True)
        if box:
            a,b=drag['start'],drag['pos']
            if a is None:
                emit('LINES',[(0,b.y),(reg.width,b.y),(b.x,0),(b.x,reg.height)],(1,1,1,.6))
            else:
                corners=[a,(a.x,b.y),b,(b.x,a.y)]
                emit('TRI_FAN',corners,(.25,.55,1,.14))
                segments(corners+[a],(.85,.92,1,.95))
    finally:gpu.state.blend_set(old)

def aligned(row,side):
    other=3-side
    axis=row[side]-row[0]
    if axis.length>1e-7:row[other]=row[0]-axis.normalized()*(row[other]-row[0]).length

def apply(o,rows):
    fs=mapping(o)
    write(fs,rows)
    if o.get(ORIENT):orient(o,fs)
    refresh(o)

def cancel():
    global drag
    state,drag=drag,None
    if isinstance(state,dict):
        state["reg"].tag_redraw()
        return
    if state and state[0] in bpy.data.objects:
        o=bpy.data.objects[state[0]]
        if o.session_uid==state[1] and MODE in o:apply(o,state[5])

def event(ctx,e):
    global drag
    if isinstance(drag,dict):
        o=target(ctx)
        if not o or o.session_uid!=drag['uid'] or e.type in {'ESC','RIGHTMOUSE','WINDOW_DEACTIVATE'}:
            cancel()
            return True
        reg=drag['reg']
        drag['pos']=Vector((e.mouse_x-reg.x,e.mouse_y-reg.y))
        if e.type=='LEFTMOUSE':
            if e.value=='PRESS':
                drag['start']=drag['pos']
                if e.shift:drag['keep']=selected(o,len(drag['points']))
            elif e.value=='RELEASE' and drag['start'] is not None:
                state,drag=drag,None
                hits=boxed(state)
                choose(o,hits)
                if state['direct'] and not boxed(dict(state,keep=frozenset())):
                    # No path points in the rectangle: keep native object selection.
                    a,b=state['start'],state['pos']
                    with ctx.temp_override(area=state['area'],region=reg):
                        if (b-a).length<4*ctx.preferences.system.ui_scale:
                            bpy.ops.view3d.select('EXEC_DEFAULT',True,location=(int(a.x),int(a.y)),toggle=state['add'],deselect_all=not state['add'])
                            return True
                        bpy.ops.view3d.select_box('EXEC_DEFAULT',True,
                            xmin=int(min(a.x,b.x)),xmax=int(max(a.x,b.x)),
                            ymin=int(min(a.y,b.y)),ymax=int(max(a.y,b.y)),
                            mode='ADD' if state['add'] else 'SET',wait_for_input=False)
        reg.tag_redraw()
        return True
    if drag:
        name,uid,reg,rv,mat,original,i,j,anchor,group,grab,axis=drag
        o=bpy.data.objects.get(name)
        if not o or o.session_uid!=uid:
            drag=None
            return True
        if e.type in {'ESC','RIGHTMOUSE','WINDOW_DEACTIVATE'} or ctx.mode!='OBJECT':
            cancel()
            return True
        if (grab and e.type in {'LEFTMOUSE','RET','NUMPAD_ENTER'} and e.value=='PRESS') or (not grab and e.type=='LEFTMOUSE' and e.value=='RELEASE'):
            drag=None
            if controls(mapping(o))!=original:bpy.ops.ed.undo_push(message='PotatoKey · Spatial Path')
            elif not grab and not j:choose(o,{i})
            return True
        if e.type in {'X','Y','Z'} and e.value=='PRESS':
            axis=drag[-1]=None if axis==e.type else e.type
        elif e.type!='MOUSEMOVE':return True
        world=mat@original[i][j]
        pos=Vector((e.mouse_x-reg.x,e.mouse_y-reg.y))
        if not grab and (pos-anchor).length<2*ctx.preferences.system.ui_scale:pos=anchor
        def unproject(xy):return view.region_2d_to_location_3d(reg,rv,xy,world)
        delta=unproject(pos)-unproject(anchor)
        if axis:
            direction=Vector(tuple(float(a==axis) for a in 'XYZ'))
            screen=view.location_3d_to_region_2d(reg,rv,world+direction)
            base=view.location_3d_to_region_2d(reg,rv,world)
            if screen is not None and base is not None and (screen-base).length>1:
                line=(screen-base).normalized()
                delta=direction*((pos-anchor).dot(line)/(screen-base).length)
            else:delta=direction*((pos.y-anchor.y)*(unproject(anchor+Vector((0,1)))-unproject(anchor)).length)
        d=mat.inverted_safe().to_3x3()@delta
        rows=[[v.copy() for v in row] for row in original]
        if j:
            rows[i][j]+=d
            if o[MODE]=='ALIGNED' and not e.alt:aligned(rows[i],j)
        else:
            for index in group:
                for v in rows[index]:v+=d
        apply(o,rows)
        return True
    if e.type not in {'LEFTMOUSE','B','G','ESC','X','DEL'} or e.value!='PRESS' or e.ctrl or e.alt or ctx.screen.is_animation_playing:return False
    if e.shift and e.type!='LEFTMOUSE':return False
    o=target(ctx)
    if picked and (not o or o.session_uid!=picked[0]):choose(None,())
    if not o or o.pm_lock or not o.is_editable:return False
    for area in ctx.screen.areas:
        if area.type!='VIEW_3D':continue
        under=[r for r in area.regions if r.width>1 and r.height>1 and r.x<=e.mouse_x<r.x+r.width and r.y<=e.mouse_y<r.y+r.height]
        if any(r.type in {'UI','TOOLS','HEADER','TOOL_HEADER'} for r in under):continue
        for reg in under:
            if reg.type!='WINDOW':continue
            rv=reg.data
            fs=mapping(o)
            if len(fs)!=3 or not rv:continue
            mat=basis(o)
            rows=controls(fs)
            timing=tracks(o,PATH)
            if not timing or not timing[0].keyframe_points:continue
            shifts=node_offsets(o,offsets(o),timing[0],len(rows))
            anchor=Vector((e.mouse_x-reg.x,e.mouse_y-reg.y))
            group=selected(o,len(rows))
            if e.type=='ESC':
                if not group:return False
                choose(o,())
                return True
            if e.type in {'X','DEL'}:
                # The highlighted points go, not the layer that carries them.
                if not group or e.is_repeat:return bool(group)
                from . import path_keys
                path_keys.discard(o,timing[0],group)
                choose(o,())
                bpy.ops.ed.undo_push(message='PotatoKey · 删除路径点')
                return True
            hits=[]
            if e.type=='LEFTMOUSE':
                for i,j,p in handles(rows):
                    pt=project(reg,rv,mat,p+shifts[i])
                    if pt is not None:hits.append(((pt-anchor).length,j,i))
            direct=e.type=='LEFTMOUSE' and (not hits or min(hits)[0]>8*ctx.preferences.system.ui_scale)
            if direct:
                tool=ctx.workspace.tools.from_space_view3d_mode('OBJECT')
                if not tool or tool.idname!='builtin.select_box':
                    if picked:choose(o,())
                    return False
            if direct or e.type=='B':
                points=[project(reg,rv,mat,row[0]+shifts[i]) for i,row in enumerate(rows)]
                drag=dict(uid=o.session_uid,reg=reg,points=points,pos=anchor,area=area,direct=direct,add=e.shift,
                          start=anchor if direct else None,keep=group if e.shift else frozenset())
                reg.tag_redraw()
                return True
            grab=e.type=='G'
            if grab:
                if not group:return False
                i,j=min(group),0
            else:
                dist,j,i=min(hits)
                if e.shift and j:return False
                if not j:
                    if e.shift:
                        choose(o,group^{i})
                        return True
                    if i not in group:group={i}
                    choose(o,group)
            mat.translation+=mat.to_3x3()@shifts[i]
            drag=[o.name,o.session_uid,reg,rv,mat,rows,i,j,anchor,group,grab,None]
            return True
    return False


class PM_OT_spatial(bpy.types.Operator):
    bl_idname='pm.spatial'
    bl_label='PotatoKey · Spatial Path'
    bl_options={'UNDO','REGISTER'}
    action:bpy.props.StringProperty(options={'SKIP_SAVE'})

    def execute(self,ctx):
        from . import runner,guard
        o=ctx.view_layer.objects.active
        if ctx.mode!='OBJECT' or not o or not o.select_get() or ctx.screen.is_animation_playing or drag:return {'CANCELLED'}
        op=self.action
        try:
            guard(o)
            if op=='ENABLE':
                enable(o)
            elif MODE not in o:return {'CANCELLED'}
            elif op=='UNLOCK':unlock(o)
            elif op in {'RESTORE','BAKE'}:restore(o,op=='BAKE')
            elif op=='SPLIT':separate(o)
            elif op=='HIDE':
                if o.get(HIDE):del o[HIDE]
                else:o[HIDE]=True
            elif op=='ORIENT':
                if o.get(ORIENT):unorient(o)
                else:
                    reason=orientation_limit(o)
                    if reason:raise ValueError(reason)
                    orient(o,mapping(o))
                    o[ORIENT]=True
            elif op in {'ALIGNED','FREE','VECTOR'}:
                rows=controls(mapping(o))
                for i,(p,l,r) in enumerate(rows):
                    if op=='VECTOR':
                        if i:l[:]=p.lerp(rows[i-1][0],1/3)
                        if i+1<len(rows):r[:]=p.lerp(rows[i+1][0],1/3)
                    elif op=='ALIGNED' and 0<i<len(rows)-1:aligned(rows[i],2)
                o[MODE]=op
                apply(o,rows)
            else:return {'CANCELLED'}
            refresh(o)
            if runner and op in {'ENABLE','BAKE','RESTORE','SPLIT'}:
                runner.focus_layers([o.name])
                runner.opened.add(o.name)
                runner.filt[o.name]='U' if op=='ENABLE' else 'location'
                (runner.axes.add if op=='SPLIT' else runner.axes.discard)((o.name,'location'))
                if op=='ENABLE':runner.focus(ctx,PATH,0)
                runner.area.tag_redraw()
            return {'FINISHED'}
        except (ValueError,RuntimeError) as exc:
            self.report({'WARNING'},language.native(str(exc)))
            return {'CANCELLED'}

class PM_MT_spatial(bpy.types.Menu):
    bl_idname='PM_MT_spatial'
    bl_label='Spatial Path'
    def draw(self,ctx):
        o=ctx.view_layer.objects.active
        def item(op,label,active=False):
            self.layout.operator('pm.spatial',text=language.native(label),translate=False,
                                 icon='CHECKMARK' if active else 'NONE').action=op
        if not o or MODE not in o:
            item('ENABLE','启用空间路径')
            self.layout.label(text=language.native('每段采用位移最大轴的缓动'),translate=False)
            return
        if BASE not in o:item('UNLOCK','启用自由移动')
        item('HIDE','显示轨迹' if o.get(HIDE) else '隐藏轨迹')
        for op,label in [('FREE','自由手柄'),('ALIGNED','对齐手柄'),('VECTOR','直线手柄')]:
            item(op,label,o[MODE]==op)
        reason=orientation_limit(o)
        if reason:
            row=self.layout.row()
            row.enabled=False
            row.operator('pm.spatial',text=language.native('沿路径朝向'),translate=False).action='ORIENT'
            self.layout.label(text=language.native(reason),translate=False,icon='INFO')
        else:item('ORIENT','沿路径朝向',bool(o.get(ORIENT)))
        self.layout.separator()
        item('SPLIT','分离成 X / Y / Z')
        item('BAKE','逐帧烘焙位置')
        item('RESTORE','还原原始位置动画')

def register():
    global handle
    bpy.utils.register_class(PM_OT_spatial)
    bpy.utils.register_class(PM_MT_spatial)
    handle=bpy.types.SpaceView3D.draw_handler_add(draw,(),'WINDOW','POST_PIXEL')

def unregister():
    global handle
    cancel()
    if handle:bpy.types.SpaceView3D.draw_handler_remove(handle,'WINDOW')
    handle=None
    bpy.utils.unregister_class(PM_MT_spatial)
    bpy.utils.unregister_class(PM_OT_spatial)


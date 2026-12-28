"""Native object origins. Translate geometry opposite the change of basis."""
import bpy, math
from contextlib import ExitStack
from mathutils import Vector, Matrix, Euler, Quaternion
from . import motion_tools as motion, spatial

def validate(o):
    from . import guard
    if o.type not in {'MESH','CURVE','SURFACE'} or o.mode!='OBJECT':
        raise ValueError('请在物体模式下选择网格或曲线')
    guard(o)
    if (not o.is_editable or o.override_library or len(o.users_scene)!=1 or o.constraints or o.rigid_body
        or o.parent and o.parent_type!='OBJECT' or any(o.lock_location)):
        raise ValueError('请检查图层锁定、约束或父级')
    if any(c.parent_type!='OBJECT' or not c.is_editable or c.pm_lock for c in o.children):
        raise ValueError('请检查子级锁定或顶点父级')
    if any(m.show_viewport and m.type in {'MIRROR','SCREW','SIMPLE_DEFORM','ARRAY','DISPLACE','WARP','CAST','ARMATURE'} for m in o.modifiers):
        raise ValueError('修改器可能依赖原点，未移动')
    if o.animation_data and any(not spatial.owned(f) for f in o.animation_data.drivers):
        raise ValueError('驱动变换暂不支持移动原点')
    if o.get(spatial.ORIENT):raise ValueError('请先关闭空间路径自动朝向')

def offsets(o,local,frames,tracks):
    rotation={'QUATERNION':'rotation_quaternion','AXIS_ANGLE':'rotation_axis_angle'}.get(o.rotation_mode,'rotation_euler')
    if any(path.startswith('delta_rotation') or path=='delta_scale' for path,i in tracks):
        raise ValueError('增量旋转或缩放动画暂不支持补偿')
    def values(path,t):
        return [tracks[path,i].evaluate(t) if (path,i) in tracks else v for i,v in enumerate(getattr(o,path))]
    result=[]
    for t in frames:
        v=values(rotation,t)
        if rotation=='rotation_quaternion':q=Quaternion(v).normalized()
        elif rotation=='rotation_axis_angle':q=Quaternion(Vector(v[1:]),v[0])
        else:q=Euler(v,o.rotation_mode).to_quaternion()
        dq=o.delta_rotation_quaternion.normalized() if rotation=='rotation_quaternion' else o.delta_rotation_euler.to_quaternion()
        scaled=Vector(x*y*z for x,y,z in zip(local,values('scale',t),o.delta_scale))
        result.append(Vector(values('delta_location',t))+(dq@q)@scaled)
    return result

def plan(ctx,o,target):
    from . import curves
    validate(o)
    if abs(o.matrix_world.to_3x3().determinant())<1e-15:raise ValueError('当前缩放不可逆，无法移动原点')
    local=o.matrix_world.inverted()@target
    delta=o.matrix_basis.to_3x3()@local
    fs=[f for f in curves(o) if f.keyframe_points]
    tracks={(f.data_path,f.array_index):f for f in fs}
    if len(tracks)!=len(fs):raise ValueError('多层动画暂不支持移动原点')
    for f in fs:
        if f.data_path in {'location','delta_location',spatial.BACKUP,'scale'} or 'rotation' in f.data_path:
            motion.writable(f)
    dynamic=[f for f in fs if f.data_path in {'scale','delta_scale'} or f.data_path.startswith(('rotation_','delta_rotation_'))]
    extra=None
    if dynamic and all(all(abs(val-f.keyframe_points[0].co.y)<1e-8
            for k in f.keyframe_points for val in (k.co.y,k.handle_left.y,k.handle_right.y)) for f in dynamic):
        dynamic=[]
    if dynamic:
        if spatial.MODE in o:raise ValueError('空间路径叠加旋转缩放动画暂不支持补偿')
        ad=o.animation_data
        bags=[bag for layer in ad.action.layers for strip in layer.strips if (bag:=strip.channelbag(ad.action_slot))]
        if len(bags)!=1:raise ValueError('多层动画暂不支持移动原点')
        delta_tracks=[f for f in fs if f.data_path=='delta_location']
        if delta_tracks and not o.get('_pm_origin_samples'):raise ValueError('增量位置已有动画，无法安全补偿')
        times={k.co.x for f in dynamic+delta_tracks for k in f.keyframe_points}
        if max(times)-min(times)>20000:raise ValueError('动画跨度超过两万帧')
        times.update(range(math.floor(min(times)),math.ceil(max(times))+1))
        times.add(ctx.scene.frame_current_final)
        times=sorted(times)
        values=offsets(o,local,times,tracks)
        extra=bags[0],times,values
    return o,local,delta,fs,extra

def reset_data(o,original,copy):
    o.data=original
    if not copy.users:bpy.data.batch_remove(ids=[copy])

def reset_keys(f,data):
    f.keyframe_points.clear()
    if data:
        f.keyframe_points.add(len(data))
        motion.restore(f,data)

def shift_curve(f,d,undo):
    from . import key_data
    if not d:return
    undo.callback(motion.restore,f,[key_data(k) for k in f.keyframe_points])
    for k in f.keyframe_points:k.co_ui.y+=d
    motion.flush(f)

def apply(ctx,objects,targets):
    from . import key_data
    ctx.view_layer.update()
    plans=[plan(ctx,o,t) for o,t in zip(objects,targets)]
    with ExitStack() as undo:
        for o,local,delta,fs,extra in plans:
            if local.length<1e-7:continue
            data=o.data
            if data.users>1 or data.library:
                copy=data.copy()
                undo.callback(reset_data,o,data,copy)
                o.data=data=copy
            data.transform(Matrix.Translation(-local),shape_keys=True)
            undo.callback(data.transform,Matrix.Translation(local),shape_keys=True)
            data.update_tag()
            for child in o.children:
                inv=child.matrix_parent_inverse.copy()
                undo.callback(setattr,child,'matrix_parent_inverse',inv)
                child.matrix_parent_inverse=Matrix.Translation(-local)@inv
            if extra:
                bag,times,values=extra
                undo.callback(setattr,o,'delta_location',o.delta_location.copy())
                for i in range(3):
                    f=next((c for c in bag.fcurves if c.data_path=='delta_location' and c.array_index==i),None)
                    if f is None:
                        f=bag.fcurves.new('delta_location',index=i)
                        undo.callback(bag.fcurves.remove,f)
                    else:undo.callback(reset_keys,f,[key_data(k) for k in f.keyframe_points])
                    spatial.fill(f,[(t,v[i]) for t,v in zip(times,values)])
                    f.id_data.update_tag()
                o.delta_location=values[times.index(ctx.scene.frame_current_final)]
                if '_pm_origin_samples' not in o:
                    undo.callback(o.__delitem__,'_pm_origin_samples')
                    o['_pm_origin_samples']=True
            else:
                path='location'
                if spatial.MODE in o:
                    path=spatial.BACKUP
                    old=o['_pm_original_position'][:]
                    undo.callback(o.__setitem__,'_pm_original_position',old)
                    o['_pm_original_position']=list(Vector(old)+delta)
                    for f in spatial.mapping(o):shift_curve(f,delta[f.array_index],undo)
                else:
                    undo.callback(setattr,o,'location',o.location.copy())
                    o.location+=delta
                for f in fs:
                    if f.data_path==path:shift_curve(f,delta[f.array_index],undo)
            o.update_tag()
        ctx.view_layer.update()
        for o,target in zip(objects,targets):
            if (o.matrix_world.translation-target).length>max(.0001,target.length*2e-6):
                raise ValueError('无法准确定位原点，已取消')
        undo.pop_all()

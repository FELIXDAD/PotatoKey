"""Commit native viewport translation to spatial knots, only on auto-key."""
import bpy
from bisect import bisect_right
from collections import deque
from mathutils import Vector
from . import spatial as sp

pending={}
initial={}
history=deque(maxlen=96)

def split(a,b,c,d,u):
    ab,bc,cd=a.lerp(b,u),b.lerp(c,u),c.lerp(d,u)
    l,r=ab.lerp(bc,u),bc.lerp(cd,u)
    return ab,l,l.lerp(r,u),r,cd

def edit_rows(time,rows,t,delta,where=float):
    """Move one knot on a detached copy, shared by preview and commit.
    q splits the clock, g splits the curve where the object really is."""
    keys=time.keyframe_points
    n=len(rows)
    i=next((j for j,k in enumerate(keys) if abs(k.co.x-t)<.0001),None)
    new=i is None
    q=g=None
    if new:
        i=sum(k.co.x<t for k in keys)
        if i in (0,n):
            p=rows[0 if not i else -1][0]
            rows.insert(i,[p.copy() for _ in range(3)])
        else:
            q=max(.00001,min(.99999,time.evaluate(t)-(i-1)))
            left,right=rows[i-1],rows[i]
            g=max(.00001,min(.99999,where(q+i-1)-(i-1)))
            left[2],l,p,r,right[1]=split(left[0],left[2],right[1],right[0],g)
            rows.insert(i,[p,l,r])
    for v in rows[i]:v+=delta
    if new and i in (0,n):
        a,b=rows[:2] if i==0 else rows[-2:]
        a[2]=a[0].lerp(b[0],1/3)
        b[1]=b[0].lerp(a[0],1/3)
    return i,new,q,g

def own_table(o,f):
    if f.driver.variables[0].targets[0].id==o:return f
    # A duplicated layer still reads the original's table.
    node=f.id_data.copy()
    f=node.animation_data.drivers.find(f.data_path)
    f.driver.variables[0].targets[0].id=o
    for axis in sp.mapping(o):
        for v in axis.driver.variables:
            if v.name=='relay_distance':v.targets[0].id=node
    return f

def write_table(f,count,value):
    sp.fill(f,[(0.,value(0,0.))]+[(k+j/64,value(k,j/64)) for k in range(count) for j in range(1,65)],'BEZIER')
    keys=f.keyframe_points
    for key in keys:key.handle_left_type=key.handle_right_type='FREE'
    for k in range(count):
        for j in range(65):
            v=j/64
            lo,hi=max(0,v-1/512),min(1,v+1/512)
            dv=(value(k,hi)-value(k,lo))/(hi-lo)/192
            key=keys[k*64+j]
            if j:key.handle_left=(key.co.x-1/192,key.co.y-dv)
            if j<64:key.handle_right=(key.co.x+1/192,key.co.y+dv)
    f.update()
    f.id_data.update_tag()

def by_distance(a,b):
    """Correction that makes even progress mean even distance along one cubic."""
    p=[split(a[0],a[2],b[1],b[0],j/1024)[2] for j in range(1025)]
    length=[0.]
    for x,y in zip(p,p[1:]):length.append(length[-1]+(y-x).length)
    if length[-1]<1e-8:return lambda v:0.
    def value(v):
        want=max(0.,min(1.,v))*length[-1]
        j=max(0,min(1023,bisect_right(length,want)-1))
        step=length[j+1]-length[j]
        return (j+((want-length[j])/step if step else 0.))/1024-v
    return value

def remove(o,time,gone):
    """Delete path keys together with their knots, as After Effects does.
    Neighbouring handles stay put. False: not a one-key-per-knot path."""
    keys=time.keyframe_points
    fs=sp.mapping(o)
    n=len(keys)
    keep=[j for j in range(n) if j not in gone]
    if len(fs)!=3 or len(keep)<2 or any(len(f.keyframe_points)!=n for f in fs):return False
    if any(abs(k.co.y-j)>.0001 for j,k in enumerate(keys)):return False
    rows=sp.controls(fs)
    table=sp.lookup(o)
    if table and len(table.keyframe_points)!=64*(n-1)+1:return False
    if table:
        table=own_table(o,table)
        old=[table.evaluate(j/2048) for j in range(2048*(n-1)+1)]
        def before(k,v):
            u=max(0,min(n-1,k+v))*2048
            j=min(2048*(n-1)-1,int(u))
            return old[j]+(old[j+1]-old[j])*(u-j)
        parts=[(lambda v,a=a:before(a,v)) if b==a+1 else by_distance(rows[a],rows[b]) for a,b in zip(keep,keep[1:])]
    grips=[(k.handle_left.copy(),k.handle_right.copy()) for k in keys]
    for j in sorted(gone,reverse=True):keys.remove(keys[j],fast=True)
    for new,j in enumerate(keep):
        k=keys[new]
        k.co.y=new
        for side,v in zip(('handle_left','handle_right'),grips[j]):setattr(k,side,(v.x,v.y-j+new))
    time.update()
    rows=[rows[j] for j in keep]
    for f in fs:sp.fill(f,[(j,0.) for j in range(len(rows))],'BEZIER')
    sp.write(fs,rows)
    if table:write_table(table,len(rows)-1,lambda k,v:parts[k](v))
    if o.get(sp.ORIENT):sp.orient(o,fs)
    time.id_data.update_tag()
    o.update_tag(refresh={'TIME','OBJECT'})
    return True

def own(o):
    """Give a duplicated layer its own distance table before its timing changes."""
    f=sp.lookup(o)
    if f and f.driver.variables[0].targets[0].id!=o:own_table(o,f)

def piece(a,b,u,v):
    """The part of one cubic between two parameters. u>v runs it backwards."""
    points=a[0],a[2],b[1],b[0]
    def blossom(*ts):
        row=points
        for t in ts:row=[p.lerp(q,t) for p,q in zip(row,row[1:])]
        return row[0]
    return blossom(u,u,u),blossom(u,u,v),blossom(u,v,v),blossom(v,v,v)

def seat(o):
    """Path key number j sits on knot number j. After keys were pasted, reversed
    or given another value, rebuild the knots so each key keeps the point it asked for."""
    time=next(iter(sp.tracks(o,sp.PATH)),None)
    fs=sp.mapping(o)
    if len(fs)!=3:return False
    keys=time.keyframe_points if time else ()
    if len(keys)<2:return dissolve(o,time)
    rows=sp.controls(fs)
    last=len(rows)-1
    if len(keys)==len(rows) and all(abs(k.co.y-j)<1e-4 for j,k in enumerate(keys)):return False
    if last<1:return False
    own(o)
    table=sp.lookup(o)
    old=[table.evaluate(j/2048) for j in range(2048*last+1)] if table else None
    def where(u):
        u=max(0.,min(last,u))
        if not old:return u
        k=min(2048*last-1,int(u*2048))
        return u+old[k]+(old[k+1]-old[k])*(u*2048-k)
    want=[max(0.,min(last,k.co.y)) for k in keys]
    want=[float(round(v)) if abs(v-round(v))<1e-4 else v for v in want]
    curve=[]
    parts=[]
    for a,b in zip(want,want[1:]):
        s=min(int(min(a,b)),last-1)
        if a==b:
            p=sp.sample_rows(rows,where(a))
            curve.append((p,p.copy(),p.copy(),p.copy()))
            parts.append(lambda w:0.)
        elif max(a,b)<=s+1:
            u,v=where(a)-s,where(b)-s
            curve.append(piece(rows[s],rows[s+1],u,v))
            parts.append((lambda w,a=a,b=b,u=u+s,v=v+s:(where(a+(b-a)*w)-u)/(v-u)-w) if old and abs(v-u)>1e-9 else (lambda w:0.))
        else:
            # A jump to a distant knot has no curve of its own: go straight, as After Effects does.
            p,q=(sp.sample_rows(rows,where(v)) for v in (a,b))
            curve.append((p,p.lerp(q,1/3),p.lerp(q,2/3),q))
            parts.append(lambda w:0.)
    made=[]
    for j in range(len(keys)):
        p=curve[j][0] if j<len(curve) else curve[-1][3]
        made.append([p.copy(),(curve[j-1][2] if j else p).copy(),(curve[j][1] if j<len(curve) else p).copy()])
    saved=[(k.co.copy(),k.handle_left.copy(),k.handle_right.copy(),k.handle_left_type,k.handle_right_type) for k in keys]
    def eased(j,h,seg):
        """A grip's height, on the same share of its own span as before."""
        t,v=saved[seg][0],saved[seg+1][0]
        rise=v.y-t.y
        share=(h.y-t.y)/rise if abs(rise)>1e-6 else (h.x-t.x)/(v.x-t.x)
        return seg+share
    for j,(k,row) in enumerate(zip(keys,saved)):
        k.handle_left_type=k.handle_right_type='FREE'
        k.co.y=j
    for j,(k,(co,l,r,lt,rt)) in enumerate(zip(keys,saved)):
        ly=eased(j,l,j-1) if j else j
        ry=eased(j,r,j) if j+1<len(keys) else j
        k.handle_left,k.handle_right=(l.x,ly),(r.x,ry)
        dl,dr=co.x-l.x,r.x-co.x
        joined=dl>1e-6 and dr>1e-6 and abs((j-ly)/dl-(ry-j)/dr)<1e-4
        k.handle_left_type='FREE' if lt=='ALIGNED' and not joined else lt
        k.handle_right_type='FREE' if rt=='ALIGNED' and not joined else rt
    time.update()
    for f in fs:sp.fill(f,[(j,0.) for j in range(len(made))],'BEZIER')
    sp.write(fs,made)
    if table:write_table(sp.lookup(o),len(made)-1,lambda k,v:parts[k](v))
    if o.get(sp.ORIENT):sp.orient(o,fs)
    time.id_data.update_tag()
    o.update_tag(refresh={'TIME','OBJECT'})
    return True

def discard(o,time,gone):
    """Delete path points picked in the 3D View."""
    from . import runner
    keys=time.keyframe_points
    if not remove(o,time,gone):
        for j in sorted((j for j in gone if j<len(keys)),reverse=True):keys.remove(keys[j],fast=True)
        time.update()
        seat(o)
    if runner:
        runner.marked={k for k in runner.marked if k[0]!=o.name}
        runner.speed_view=runner.value_view=None
        runner.redraw_views()
    sp.refresh(o)

def dissolve(o,time):
    """One key or none left: the layer rests where that key was, with a plain position again."""
    from . import curves
    keys=time.keyframe_points if time else ()
    rows=sp.controls(sp.mapping(o))
    u=keys[0].co.y if keys else o[sp.PROGRESS]
    frame=keys[0].co.x if keys else None
    place=sp.sample_rows(rows,sp.travelled(o)(max(0.,min(len(rows)-1,u))))
    if sp.BASE in o:place+=o.location-Vector(o[sp.BASE])
    table=sp.lookup(o)
    node=table.id_data if table else None
    sp.restore(o)
    for layer in o.animation_data.action.layers:
        for strip in layer.strips:
            bag=strip.channelbag(o.animation_data.action_slot)
            for f in [f for f in bag.fcurves if f.data_path=='location'] if bag else ():bag.fcurves.remove(f)
    o.location=place
    if frame is not None:o.keyframe_insert('location',frame=frame)
    if node and node.name.startswith('.Relay distance') and not node.users:bpy.data.node_groups.remove(node)
    sp.refresh(o)
    return True

def seat_all(scene):
    """Run after any edit of keys, before its undo step is closed."""
    done=False
    for o in scene.objects:
        if sp.MODE in o and o.is_editable and o.animation_data:done|=seat(o)
    if done:scene.frame_set(scene.frame_current,subframe=scene.frame_subframe)
    return done

def relink(o,f,i,q,g):
    """Rebuild PotatoDrop's distance correction around the inserted knot."""
    n=round(f.keyframe_points[-1].co.x)
    if len(f.keyframe_points)!=64*n+1:return
    f=own_table(o,f)
    old=[f.evaluate(j/2048) for j in range(2048*n+1)]
    def at(u):
        u=max(0,min(n,u))*2048
        k=min(2048*n-1,int(u))
        return old[k]+(old[k+1]-old[k])*(u-k)
    def value(k,v):
        if q is None:
            if k==min(i,n):return 0.
        elif k==i-1:return (q*v+at(k+q*v))/g-v
        elif k==i:
            u=q+(1-q)*v
            return (u+at(k-1+u)-g)/(1-g)-v
        return at(k-(k>i)+v)
    write_table(f,n+1,value)

def preview(o,time,rows):
    state=pending.get(o.session_uid)
    if not state:return None
    _,t,_,base=state
    delta=o.location-base
    keys=time.keyframe_points
    if delta.length<1e-7 or len(keys)!=len(rows) or any(abs(k.co.y-j)>.0001 for j,k in enumerate(keys)):return None
    times=[k.co.x for k in keys]
    where=sp.travelled(o)
    i,new,_,q=edit_rows(time,rows,t,delta,where)
    if new:times.insert(i,t)
    def progress(frame):
        u=where(time.evaluate(frame))
        if not new:return u
        if i==0:return max(0,(frame-t)/(times[1]-t)) if frame<times[1] else u+1
        if i==len(rows)-1:return min(i,i-1+(frame-times[i-1])/(t-times[i-1])) if frame>times[i-1] else u
        if frame<times[i-1]:return u
        if frame>=times[i+1]:return u+1
        if abs(frame-t)<.0001:return i
        if keys[i-1].interpolation=='LINEAR' and where is float:
            j=i-1 if frame<t else i
            return j+(frame-times[j])/(times[j+1]-times[j])
        if keys[i-1].interpolation=='CONSTANT':return i-1 if frame<t else i
        return i-1+(u-i+1)/q if frame<t else i+(u-i+1-q)/(1-q)
    return base,times,progress

def insert(time,t,i,q):
    # One unit of progress per segment. Split both cubics, then rescale
    # each half of the timing curve to keep its incoming/outgoing ease.
    keys=time.keyframe_points
    if i==0 or i==len(keys):
        if not i:
            for k in keys:k.co_ui.y+=1
        key=keys.insert(t,float(i),options={'FAST'})
        key.interpolation='LINEAR'
        if i:keys[i-1].interpolation='LINEAR'
        time.update()
        return i
    a,b=keys[i-1],keys[i]
    kind=a.interpolation
    if kind=='BEZIER':
        cubic=(a.co.copy(),a.handle_right.copy(),b.handle_left.copy(),b.co.copy())
        lo,hi=0.,1.
        for _ in range(28):
            u=(lo+hi)/2
            if split(*cubic,u)[2].x<t:lo=u
            else:hi=u
        al,ml,_,mr,br=split(*cubic,u)
        for v in (al,ml):v.y=i-1+(v.y-i+1)/q
        for v in (mr,br):v.y=i+(v.y-i+1-q)/(1-q)
    for k in list(keys)[i:]:k.co_ui.y+=1
    keys.insert(t,float(i),options={'FAST'})
    a,m,b=keys[i-1:i+2]
    m.interpolation=kind
    if kind=='BEZIER':
        a.handle_right_type=m.handle_left_type=m.handle_right_type=b.handle_left_type='FREE'
        a.handle_right,m.handle_left,m.handle_right,b.handle_left=al,ml,mr,br
    time.update()
    return i

def snapshot(o):
    from . import key_data
    return {f.array_index:[key_data(k) for k in f.keyframe_points] for f in sp.tracks(o,'location')}

def remember(ctx,e):
    if e.type not in {'G','LEFTMOUSE'} or e.value!='PRESS' or ctx.mode!='OBJECT':return
    initial.clear()
    for o in ctx.selected_objects:
        if sp.BASE in o:initial[o.session_uid]=o.location.copy()

def signature(o):
    # Native undo captures the translation just before depsgraph evaluation.
    # Only replay that exact state, never a later edit to the same frame.
    return (o.session_uid,o.animation_data.action.session_uid,
            tuple((f.data_path,f.array_index,tuple((tuple(k.co),tuple(k.handle_left),
                tuple(k.handle_right),k.interpolation) for k in f.keyframe_points))
                  for f in sp.tracks(o,'location')+sp.tracks(o,sp.PATH)+sp.mapping(o)))

def commit(o,t,old,base,delta=None):
    from . import write_key,guard,runner
    try:guard(o)
    except ValueError:return
    fs=sp.mapping(o)
    timing=sp.tracks(o,sp.PATH)
    if len(fs)!=3 or len(timing)!=1:return
    time=timing[0]
    keys=time.keyframe_points
    if not keys or any(len(f.keyframe_points)!=len(keys) for f in fs):return
    if any(abs(k.co.y-j)>.0001 for j,k in enumerate(keys)):return
    axes=sp.tracks(o,'location')
    if not any(abs(k.co.x-t)<.0001 for f in axes for k in f.keyframe_points):return
    replay=delta is not None
    if not replay:delta=o.location-base
    if delta.length<1e-7:return
    rows=sp.controls(fs)
    before=signature(o) if not replay else None
    i,new,q,g=edit_rows(time,rows,t,delta,sp.travelled(o))
    if new:
        table=sp.lookup(o)
        if table:relink(o,table,i,q,g)
        insert(time,t,i,q)
        for f in fs:sp.fill(f,[(j,0.) for j in range(len(rows))],'BEZIER')
    for f in axes:
        saved=old.get(f.array_index,[])
        f.keyframe_points.clear()
        if saved:
            f.keyframe_points.add(len(saved))
            for k,data in zip(f.keyframe_points,saved):write_key(k,data,data[0][0])
        f.update()
    o.location=base
    sp.write(fs,rows)
    if o.get(sp.ORIENT):sp.orient(o,fs)
    time.id_data.update_tag()
    o.update_tag(refresh={'TIME','OBJECT'})
    sp.sync_camera_gizmo(o)
    if not replay:history.append((before,t,old,base,delta.copy()))
    if runner and not replay and runner.obj==o.name:
        runner.focus(bpy.context,sp.PATH,0)
        runner.marked={(o.name,sp.PATH,0,keys[i].co.x)}
        runner.opened.add(o.name)
        runner.filt[o.name]='U'
        runner.redraw_views()

@bpy.app.handlers.persistent
def update(scene,graph):
    from . import runner
    ctx=bpy.context
    if (not runner or sp.drag or not ctx.window or graph.mode!='VIEWPORT' or ctx.window!=runner.win
            or ctx.mode!='OBJECT' or scene!=ctx.scene or not scene.tool_settings.use_keyframe_insert_auto):
        pending.clear()
        return
    moving=any(op.bl_idname=='TRANSFORM_OT_translate' for op in ctx.window.modal_operators)
    if moving:
        for o in ctx.selected_objects:
            if sp.BASE not in o or o.session_uid in pending or o.pm_lock or not o.is_editable:continue
            t=scene.frame_current+scene.frame_subframe
            base=initial.get(o.session_uid,Vector(o[sp.BASE])).copy()
            for axis,f in sp.offsets(o).items():base[axis]=f.evaluate(t)
            pending[o.session_uid]=(o.name,t,snapshot(o),base)
        return
    if not pending:return
    jobs=pending.copy()
    pending.clear()
    initial.clear()
    ops=ctx.window_manager.operators
    if not ops or ops[-1].bl_idname!='TRANSFORM_OT_translate':return
    for uid,(name,t,old,base) in jobs.items():
        o=scene.objects.get(name)
        if o and o.session_uid==uid and sp.BASE in o and snapshot(o)!=old:
            commit(o,t,old,base)

@bpy.app.handlers.persistent
def replay_move(scene,*_):
    pending.clear()
    initial.clear()
    if not history:return
    objects={o.session_uid:o for o in scene.objects if sp.BASE in o}
    states={uid:signature(o) for uid,o in objects.items() if o.animation_data and o.animation_data.action}
    seen=set()
    for state,t,old,base,delta in reversed(history):
        uid=state[0]
        if uid in seen:continue
        if states.get(uid)==state:
            seen.add(uid)
            commit(objects[uid],t,old,base,delta)

@bpy.app.handlers.persistent
def clear(*_):
    pending.clear()
    initial.clear()
    history.clear()

def register():
    bpy.app.handlers.depsgraph_update_post.append(update)
    bpy.app.handlers.undo_post.append(replay_move)
    bpy.app.handlers.redo_post.append(replay_move)
    bpy.app.handlers.load_pre.append(clear)

def unregister():
    if update in bpy.app.handlers.depsgraph_update_post:bpy.app.handlers.depsgraph_update_post.remove(update)
    bpy.app.handlers.undo_post.remove(replay_move)
    bpy.app.handlers.redo_post.remove(replay_move)
    bpy.app.handlers.load_pre.remove(clear)
    clear()


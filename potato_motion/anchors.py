"""Viewport placement for PotatoKey anchor controllers."""
import bpy, blf, gpu, math
from mathutils import Vector, Matrix
from bpy_extras import view3d_utils as view
from gpu_extras.batch import batch_for_shader
from . import motion_tools as motion, language

state=None
hint='锚点   单击定位 · 拖动橙色圆环 · Ctrl 吸附顶点 · Esc 取消'

def redraw():
    for a in bpy.context.screen.areas:
        if a.type=='VIEW_3D':a.tag_redraw()

def close():
    global state
    state=None
    redraw()

def region_at(ctx,e):
    for a in ctx.screen.areas:
        if a.type!='VIEW_3D':continue
        under=[r for r in a.regions if r.width>1 and r.height>1 and r.x<=e.mouse_x<r.x+r.width and r.y<=e.mouse_y<r.y+r.height]
        if any(r.type in {'UI','TOOLS','HEADER','TOOL_HEADER'} for r in under):continue
        for r in under:
            if r.type=='WINDOW' and r.data:return r

def grid(obj):
    bounds=list(zip(*motion.corners(obj,Matrix.Identity(4))))
    axes=[(min(v),(min(v)+max(v))/2,max(v)) for v in bounds]
    return [obj.matrix_world@Vector((x,y,z)) for z in axes[2] for y in axes[1] for x in axes[0]]

def targets(pm,ctx,viewport=None):
    if ctx.mode!='OBJECT' or ctx.screen.is_animation_playing:
        raise ValueError('请停止播放并回到物体模式')
    spaces=[viewport] if viewport else [space for _,space in pm.solo_areas()]
    objects=[o for o in ctx.view_layer.objects if o.select_get() and any(o.visible_get(viewport=v) for v in spaces)]
    if not objects:raise ValueError('请先选择图层')
    if not any(a.type=='VIEW_3D' for a in ctx.screen.areas):raise ValueError('请先打开三维视图')
    return objects

def begin(pm,ctx,viewport=None):
    global state
    if state:
        close()
        return
    try:
        objects=targets(pm,ctx,viewport)
        ctx.view_layer.update()
        objects.sort(key=lambda o:o!=ctx.view_layer.objects.active)
        items=[]
        for o in objects:
            from . import origins
            o=motion.anchor_ref(o)
            if any(row[1]==o.session_uid for row in items):continue
            origins.validate(o)
            items.append((o.name,o.session_uid,grid(o),o.matrix_world.translation.copy()))
        from . import spatial
        spatial.picked=None
        state=dict(items=items,frame=ctx.scene.frame_current_final,scene=ctx.scene.session_uid,
                   drag=None,hover=None,delta=Vector(),axis=None)
        redraw()
    except (ValueError,RuntimeError) as exc:pm.report({'WARNING'},language.native(str(exc)))

def positions():
    hover=state['hover']
    return [points[hover] if hover is not None else origin+state['delta'] for _,_,points,origin in state['items']]

def commit(pm,ctx):
    try:
        objects=[ctx.view_layer.objects.get(n) for n,uid,_,_ in state['items']]
        if any(not o or o.session_uid!=item[1] or o.pm_lock or not o.is_editable for o,item in zip(objects,state['items'])):return
        from . import origins
        origins.apply(ctx,objects,positions())
        pm.apply_layer_selection(ctx,[o.name for o in reversed(objects)])
        pm.sync_handle()
        bpy.ops.ed.undo_push(message='PotatoKey · Anchor')
    except (ValueError,RuntimeError,TypeError) as exc:pm.report({'WARNING'},language.native(str(exc)))
    finally:close()

def pixel(reg,p):
    return view.location_3d_to_region_2d(reg,reg.data,p)

def draw():
    ctx=bpy.context
    reg=ctx.region
    if not state or reg.type!='WINDOW' or not reg.data or ctx.scene.session_uid!=state['scene']:return
    scale=ctx.preferences.system.ui_scale
    shader=gpu.shader.from_builtin('UNIFORM_COLOR')
    def emit(kind,verts,color):
        if not verts:return
        shader.bind()
        shader.uniform_float('color',color)
        batch_for_shader(shader,kind,{'pos':verts}).draw(shader)
    def ring(pt,r,c,fill=False):
        if pt is None:return
        pts=[pt+Vector((math.cos(i*math.pi/12),math.sin(i*math.pi/12)))*r*scale for i in range(24)]
        emit('TRI_FAN' if fill else 'LINE_STRIP',pts+[pts[0]],c)
    old=gpu.state.blend_get()
    gpu.state.blend_set('ALPHA')
    try:
        pts=[pixel(reg,v) for v in state['items'][0][2]]
        for step in (1,3,9):
            emit('LINES',[pt for i,u in enumerate(pts) if (i//step)%3==0 and u is not None and pts[i+2*step] is not None
                          for pt in (u,pts[i+2*step])],(.48,.76,1,.37))
        for pt in pts:
            ring(pt,4.5,(.025,.055,.09,1),True)
            ring(pt,3,(.36,.73,1,1),True)
        if state['hover'] is not None:
            ring(pixel(reg,state['items'][0][3]),9,(1,.58,.08,.55))
        for i,v in enumerate(positions()):
            pt=pixel(reg,v)
            if pt is None:continue
            orange=(1,.58,.08,1)
            ring(pt,9,orange)
            ring(pt,8,orange)
            ring(pt,3,orange,True)
            for d in (Vector((12,0)),Vector((0,12))):emit('LINES',[pt-d*scale,pt+d*scale],orange)
        blf.size(0,13*scale)
        blf.position(0,65*scale,35*scale,0)
        blf.color(0,1,.83,.52,1)
        blf.draw(0,language.native(hint)+('   '+state['axis'] if state['axis'] else ''))
    finally:gpu.state.blend_set(old)

def snap(ctx,reg,pos):
    # Cache projected vertices for this drag only.
    if 'vertices' not in state:
        dg=ctx.evaluated_depsgraph_get()
        cells={}
        for name,_,_,_ in state['items']:
            ob=ctx.view_layer.objects[name].evaluated_get(dg)
            if ob.type!='MESH':continue
            mat=ob.matrix_world
            for v in ob.data.vertices:
                world=mat@v.co
                p=pixel(reg,world)
                if p is not None:cells.setdefault((int(p.x//32),int(p.y//32)),[]).append((p,world))
        state['vertices']=cells
    x,y=int(pos.x//32),int(pos.y//32)
    options=[((p-pos).length,v) for a in range(x-1,x+2) for b in range(y-1,y+2)
             for p,v in state['vertices'].get((a,b),())]
    if options:
        d,v=min(options,key=lambda pair:pair[0])
        if d<=16*ctx.preferences.system.ui_scale:return v

def event(pm,ctx,e):
    if not state:
        if e.type!='Y' or e.value!='PRESS' or e.is_repeat or e.ctrl or e.shift or e.alt or e.oskey or ctx.mode!='OBJECT' or not region_at(ctx,e):return False
        reg=region_at(ctx,e)
        space=next(space for area,space in pm.solo_areas() if reg in list(area.regions))
        begin(pm,ctx,space)
        return True
    if (e.type in {'ESC','RIGHTMOUSE','WINDOW_DEACTIVATE'} or ctx.mode!='OBJECT' or ctx.screen.is_animation_playing
        or ctx.scene.session_uid!=state['scene'] or ctx.scene.frame_current_final!=state['frame']
        or (not state['drag'] and e.type=='Y' and e.value=='PRESS' and not e.is_repeat)):
        close()
        return True
    drag=state['drag']
    reg=drag[0] if drag else region_at(ctx,e)
    if not reg:
        if e.type=='LEFTMOUSE' and e.value=='PRESS':close()
        return False
    pos=Vector((e.mouse_x-reg.x,e.mouse_y-reg.y))
    _,_,points,origin=state['items'][0]
    scale=ctx.preferences.system.ui_scale
    if not drag:
        if e.type in {'MIDDLEMOUSE','WHEELUPMOUSE','WHEELDOWNMOUSE','TRACKPADPAN','TRACKPADZOOM'}:return False
        if e.type not in {'MOUSEMOVE','LEFTMOUSE'}:return True
        if e.type=='LEFTMOUSE' and e.value=='PRESS':
            for i,item in enumerate(state['items']):
                handle=pixel(reg,item[3])
                if handle is not None and (pos-handle).length<=10*scale:
                    state['items'].insert(0,state['items'].pop(i))
                    _,_,points,origin=item
                    break
        pt=pixel(reg,origin)
        near=pt is not None and (pos-pt).length<=10*scale
        hits=[((pos-p).length,i) for i,v in enumerate(points) if (p:=pixel(reg,v)) is not None]
        # In orthographic views use the middle depth where projections coincide.
        best=min(hits,key=lambda h:(round(h[0],3),sum((h[1]//k)%3!=1 for k in (1,3,9)))) if hits else None
        index=best[1] if best and best[0]<=7*scale else None
        state['hover']=index if not near else None
        if e.type=='LEFTMOUSE' and e.value=='PRESS':
            if near:
                state['click']=index
                state['drag']=(reg,pos)
            elif state['hover'] is not None:commit(pm,ctx)
            else:close()
        redraw()
        return True
    if e.type in {'X','Y','Z'} and e.value=='PRESS' and not e.is_repeat:
        state['axis']=None if e.type==state['axis'] else e.type
    start=drag[1]
    def world(p):return view.region_2d_to_location_3d(reg,reg.data,p,origin)
    target=snap(ctx,reg,pos) if e.ctrl else None
    delta=target-origin if target is not None else world(pos)-world(start)
    if state['axis']:
        direction=Vector(tuple(float(a==state['axis']) for a in 'XYZ'))
        if target is not None:delta=direction*delta.dot(direction)
        else:
            a,b=pixel(reg,origin),pixel(reg,origin+direction)
            if a is not None and b is not None and (b-a).length>1:
                delta=direction*((pos-start).dot(b-a)/(b-a).length_squared)
            else:delta=direction*((pos.y-start.y)*(world(start+Vector((0,1)))-world(start)).length)
    state['delta']=delta
    redraw()
    if e.type=='LEFTMOUSE' and e.value=='RELEASE':
        if delta.length>1e-6:commit(pm,ctx)
        elif state['click'] is not None:
            state['hover']=state['click']
            commit(pm,ctx)
        else:
            state['drag']=None
            state.pop('vertices',None)
            state['axis']=None
    return True

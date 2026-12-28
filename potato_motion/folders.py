"""Layer folders: the Outliner's collections and parent groups in the timeline.

Blender's own tree is the single source for nesting and order. Both editors read
the same sort indices, so a change on either side shows up in the other."""
import json
import re
from array import array
from types import SimpleNamespace
import bpy
from . import compositions as comps

ROOT=0
LAST=1<<30
MUTED=(.55,.55,.55,1.)
stale=True


class Item:
    """A layer, with the layers parented to it inside the same collection."""
    def __init__(self,ob,col,link,folder):
        # RNA is used within one redraw or one event only.
        self.ob=ob
        self.name=ob.name
        self.uid=ob.session_uid
        self.col=col        # The collection that really holds it.
        self.link=link
        self.folder=folder  # The folder it is displayed in.
        self.above=None     # The parent layer it is nested under.
        self.kids=[]
        self.num=None
        self.open=False

    def walk(self):
        yield self
        for kid in self.kids:yield from kid.walk()

    def members(self):
        """Shown layers in display order, itself included."""
        return [n.ob for n in self.walk() if n.num is not None]

    def names(self):
        return [n.name for n in self.walk() if n.num is not None]


class Folder(Item):
    def __init__(self,col,layer,parent,link):
        self.ob=None
        self.col=col
        self.layer=layer
        self.link=link
        self.name=col.name
        self.uid=col.session_uid if parent else ROOT
        self.folder=parent
        self.home=parent.col if parent else None
        self.above=None
        self.kids=[]
        self.num=None
        self.open=False
        self.proxy=SimpleNamespace(name='\0folder:%d'%self.uid,session_uid=-1)

    def everything(self):
        return [n.ob for n in self.walk() if n.ob]


def natural(name):
    parts=re.split(r'(\d+)',name.casefold())
    return tuple(int(p) if i%2 else p for i,p in enumerate(parts))


def outliners():
    ctx=bpy.context
    windows=getattr(ctx.window_manager,'windows',())
    for win in sorted(windows,key=lambda w:w!=ctx.window):
        for area in win.screen.areas:
            if area.type=='OUTLINER' and area.spaces.active.display_mode=='VIEW_LAYER':yield area


def sorting():
    return next((area.spaces.active.sort_method for area in outliners()),'CUSTOM')


def rank(mode,pos,item,nested=False):
    layer=item.ob is not None
    if mode=='NONE':return layer,pos
    if mode=='ALPHA':return layer,natural(item.name) if layer else pos
    index=item.link.parented_sort_index if nested else item.link.sort_index
    # The Outliner numbers new entries last, in name order, on its next redraw.
    if index<0:return LAST,layer,natural(item.name) if layer else pos
    return index,layer,pos


def tree(scene,layer=None,mode=None):
    """Everything in the scene as the Outliner nests and sorts it."""
    mode=mode or sorting()
    seen=set()
    def build(col,layer,parent,link):
        node=Folder(col,layer,parent,link)
        layers={c.collection.session_uid:c for c in layer.children} if layer else {}
        entries=[]
        for pos,(child,link) in enumerate(zip(col.children,col.collection_children)):
            sub=layers.get(child.session_uid)
            if layer and (not sub or sub.exclude):continue
            folder=build(child,sub,node,link)
            entries.append((rank(mode,pos,folder),folder))
        own={}
        for pos,(ob,link) in enumerate(zip(col.objects,col.collection_objects)):
            uid=ob.session_uid
            if uid in seen:continue
            seen.add(uid)
            own[uid]=pos,Item(ob,col,link,node)
        nested={}
        for uid,(pos,item) in own.items():
            up=item.ob.parent
            home=own.get(up.session_uid) if up else None
            if home:
                item.above=home[1]
                nested.setdefault(up.session_uid,[]).append((rank(mode,pos,item,True),item))
            else:entries.append((rank(mode,pos,item),item))
        key=lambda entry:entry[0]
        for uid,kids in nested.items():own[uid][1].kids=[n for _,n in sorted(kids,key=key)]
        node.kids=[n for _,n in sorted(entries,key=key)]
        return node
    return build(scene.collection,layer,None,None)


def order(objects,scene):
    pool={ob.session_uid:ob for ob in objects}
    out=[pool.pop(n.uid) for n in tree(scene).walk() if n.ob and n.uid in pool]
    return out+list(pool.values())


def write(node):
    """Store the current order of one level where the Outliner keeps it."""
    folder=isinstance(node,Folder)
    kids=node.kids
    if folder:
        if not kids or not (node.col.is_editable or node.col.is_embedded_data):return
        for i,kid in enumerate(kids):
            if kid.link.sort_index!=i:kid.link.sort_index=i
        return
    if not kids or not kids[0].col.is_editable:return
    # Children in other collections share this numbering, so reuse the same slots.
    slots=sorted(k.link.parented_sort_index for k in kids)
    if slots[0]<0 or len(set(slots))<len(slots):slots=range(len(kids))
    for i,kid in zip(slots,kids):
        if kid.link.parented_sort_index!=i:kid.link.parented_sort_index=i


def custom(scene):
    """Adopt the order on screen before the first manual change."""
    mode=sorting()
    if mode=='CUSTOM':return
    for node in tree(scene,mode=mode).walk():write(node)
    remember(scene)
    for area in outliners():area.spaces.active.sort_method='CUSTOM'


def permute(scene,uids):
    """Put these entries in this order; every other entry keeps its place."""
    custom(scene)
    place={uid:i for i,uid in enumerate(uids)}
    for node in tree(scene).walk():
        slots=[i for i,k in enumerate(node.kids) if k.uid in place]
        if len(slots)<2:continue
        for i,kid in zip(slots,sorted((node.kids[i] for i in slots),key=lambda k:place[k.uid])):node.kids[i]=kid
        write(node)
    remember(scene)
    for area in outliners():area.tag_redraw()


def front(scene,names):
    """New layers come first in their own level, above its folders, as in After Effects."""
    custom(scene)
    place={scene.objects[n].session_uid:i for i,n in enumerate(names)}
    for node in tree(scene).walk():
        new=[k for k in node.kids if k.uid in place]
        if not new:continue
        node.kids=sorted(new,key=lambda k:place[k.uid])+[k for k in node.kids if k.uid not in place]
        write(node)
    remember(scene)
    for area in outliners():area.tag_redraw()


def store(scene,names):
    permute(scene,[scene.objects[n].session_uid for n in names])


def adopt(scene):
    """Move the layer order saved by older versions into the Outliner, once."""
    ranks=scene.get('_pm_layer_order')
    if ranks is None:return
    from . import motion
    objects=list(motion.split_order(scene.objects))
    if len(ranks) and scene.is_editable:
        objects.sort(key=lambda ob:ranks.get(motion.stack_id(ob),-1))
        store(scene,[ob.name for ob in objects])
    del scene['_pm_layer_order']


def display(ctx):
    root=tree(ctx.scene,ctx.view_layer.layer_collection)
    # Blender's default collection and a precomposition's own one are not folders.
    folders=[k for k in root.kids if not k.ob]
    only=folders[0] if len(folders)==1 else None
    if only and (only.col.get(comps.TAG) or re.fullmatch(r'(Collection|集合)( ?\d+|\.\d+)?',only.name)):
        at=root.kids.index(only)
        only.kids=root.kids[:at]+only.kids+root.kids[at+1:]
        only.uid=ROOT
        only.folder=None
        for node in only.walk():
            if node.folder is root:node.folder=only
        root=only
    return root


def current(view,ctx):
    """The displayed tree, limited to layers that pass the list's filter."""
    root=display(ctx)
    root=next((n for n in root.walk() if view.isolated and n.uid==view.isolated),root)
    for node in root.walk():
        if node.ob:node.num=view.layer_numbers.get(node.name)
    return root


def listing(view,ctx,entries):
    """Rows as (number, object, folder, hidden); a folder's own row has no object."""
    root=display(ctx)
    nums={ob.name:num for num,ob in entries}
    whole=len(entries)==len(ctx.view_layer.objects)
    for node in root.walk():
        if node.ob:node.num=nums.get(node.name)
    forced=bool(view.search)
    rows=[]
    childless=set()
    view.containers={}
    view.trails={}
    view.treeing=False
    view.nests={}
    view.veiled=set()
    view.folder_open={}
    view.unfolded=False
    def emit(parent,folder,trail,hidden,veiled):
        for node in parent.kids:
            names=node.names()
            if not node.ob:
                if not names and not whole:continue
                view.trails[node.uid]=trail
                view.treeing=True
                node.open=view.folder_open[node.uid]=forced or node.uid==view.isolated or view.folds.get(node.uid,False)
                # A folder selected as a whole already shows it on its own row.
                if not node.open and len(names)>1 and set(names)<=set(view.layers):view.peek.difference_update(names)
                view.unfolded|=node.open and not hidden and node.uid!=view.isolated
                rows.append((0,None,node,hidden))
                emit(node,node,trail+(tint(ctx,node.col) or MUTED,),hidden or not node.open,veiled or node.layer.hide_viewport or node.col.hide_viewport)
                continue
            # One child is a chain, not a branch: list it flat. The parent column says the rest.
            chain=len(node.kids)<2
            if chain:childless.add(node.uid)
            elif node.uid in view.childless:
                # Just became a branch: do not make its children vanish.
                view.folds.setdefault(node.uid,True)
            if not names:continue
            view.trails[node.name]=trail
            if node.num is None:
                emit(node,folder,trail,hidden,veiled)
                continue
            view.containers[node.name]=folder.uid
            if veiled:view.veiled.add(node.name)
            rows.append((node.num,node.ob,folder,hidden))
            if chain:emit(node,folder,trail,hidden,veiled)
            elif len(names)>1:
                node.open=view.folder_open[node.uid]=forced or view.folds.get(node.uid,False)
                view.nests[node.name]=node.uid,node.open,len(names)-1
                view.treeing=True
                view.unfolded|=node.open and not hidden
                emit(node,folder,trail+(None,),hidden or not node.open,veiled)
    only=next((n for n in root.walk() if view.isolated and n.uid==view.isolated),None)
    if only:emit(SimpleNamespace(kids=[only]),root,(),False,False)
    else:
        view.isolated=ROOT
        emit(root,root,(),False,False)
        view.childless=childless
    return rows


def find(ctx,uid):
    return next((n for n in display(ctx).walk() if n.uid==uid),None)


def tint(ctx,col):
    tag=col.color_tag
    if not tag.startswith('COLOR_'):return None
    return (*ctx.preferences.themes[0].collection_color[int(tag[-2:])-1].color[:3],1.)


def unseen(node,layers,folders):
    """Layers under a folder whose keys show neither on their own rows nor on a subfolder's."""
    for kid in node.kids:
        if not kid.ob and kid.uid in folders:continue
        if kid.num is not None and kid.name not in layers:yield kid.ob
        yield from unseen(kid,layers,folders)


def summary(view,scene,folder,layers=(),folders=()):
    """In, out and unseen key times of a whole folder, refreshed only after an edit."""
    global stale
    from . import animated,span
    if stale and not view.drag and not bpy.context.screen.is_animation_playing:
        view.folder_cache={}
        stale=False
    members=folder.members()
    quiet=list(unseen(folder,layers,folders))
    key=(folder.uid,scene.frame_start,scene.frame_end,hash(tuple(ob.session_uid for ob in members)),
         hash(tuple(ob.session_uid for ob in quiet)))
    if key not in view.folder_cache:
        spans=[]
        times=set()
        for ob in members:
            spans.append(span(ob,scene))
        for ob in quiet:
            for fc in animated(ob):times.update(k.co.x for k in fc.keyframe_points)
        view.folder_cache[key]=(min(a for a,_ in spans),max(b for _,b in spans),sorted(times))
    return view.folder_cache[key]


def writable(col):
    if not col.is_editable and not col.is_embedded_data or col.library or col.override_library:
        raise ValueError('不能修改链接的分组')


def cid(col):
    return ROOT if col.is_embedded_data else col.session_uid


def tops(items):
    """Drop entries whose parent layer moves as well."""
    chosen={n.uid for n in items}
    def carried(node):
        node=node.above
        while node:
            if node.uid in chosen:return True
            node=node.above
    return [n for n in items if not carried(n)]


def carry(items,col):
    """Names to relink for a move; layers nested under an item travel with it."""
    return [n.name for item in items for n in item.walk() if n.col!=col]


def check(items):
    for item in items:
        for node in item.walk():
            writable(node.col)
            if node.ob.pm_lock:raise ValueError('请先解锁图层')


def place(ctx,jobs):
    """Each job is (names to relink, collection id, entry order). Nothing else changes."""
    scene=ctx.scene
    custom(scene)
    nodes=list(tree(scene).walk())
    layers={n.name:n for n in nodes if n.ob}
    holders={cid(n.col):n.col for n in nodes if not n.ob}
    moves=[]
    for names,target,_ in jobs:
        if not names:continue
        if target not in holders or any(n not in layers for n in names):raise ValueError('图层已变更')
        writable(holders[target])
        for name in names:
            node=layers[name]
            writable(node.col)
            if node.ob.pm_lock:raise ValueError('请先解锁图层')
            if node.col!=holders[target]:moves.append((node.ob,node.col,holders[target]))
    for ob,source,target in moves:
        # Memberships in other collections stay as they are.
        if ob.name not in target.objects:target.objects.link(ob)
        source.objects.unlink(ob)
    if moves:ctx.view_layer.update()
    for *_,uids in jobs:permute(scene,uids)


def spliced(level,items,at):
    """Entry ids of a level with the items inserted before position at."""
    moving={n.uid for n in items}
    kids=[k.uid for k in level.kids]
    head=[u for u in kids[:at] if u not in moving]
    return head+[n.uid for n in items]+[u for u in kids[at:] if u not in moving]


def nudge(view,ctx,names,where):
    """Jobs for up, down, top and bottom, each inside the layer's own level."""
    from . import motion
    root=current(view,ctx)
    jobs=[]
    for level in root.walk():
        kids=[k.uid for k in level.kids if k.names()]
        moving=[k.uid for k in level.kids if k.name in names and k.ob]
        if moving:
            seq=motion.stack_order(kids,moving,where)
            if seq!=kids:jobs.append(([],ROOT,seq))
    return jobs


def drop(view,ctx,y):
    """(job, line height) for the pointer while dragging layers."""
    view.drop_folder=view.drop_label=None
    root=current(view,ctx)
    nodes=list(root.walk())
    by_name={n.name:n for n in nodes if n.ob}
    by_uid={n.uid:n for n in nodes}
    names=set(view.targets(ctx,view.layers[-1],True)) if view.layers else set()
    items=tops([n for n in nodes if n.ob and n.name in names])
    spots={}
    for low,high,name in view.layer_rows:
        if name in by_name:
            node=by_name[name]
            spots[node.uid]=(low,spots.get(node.uid,(low,high))[1])
    for low,high,uid in view.folder_rows:
        if uid in by_uid:spots[uid]=(low,high)
    if not spots or not items:return None,None
    rows=sorted(((high,low,by_uid[uid]) for uid,(low,high) in spots.items()),key=lambda row:-row[0])
    high,low,node=next((row for row in rows if y>=row[1]),rows[-1])
    level=None
    if node is root or y<low and view.isolated:
        # Only this folder is listed, so nothing can be dropped beside it.
        level,at=root,0 if node is root else len(root.kids)
        after=True
    elif y<low:
        # Below the list: behind the last top-level entry.
        while node.above or node.folder is not root:node=node.above or node.folder
        after=True
    elif node.ob:
        after=y<=(low+high)/2
        if after and node.open and node.kids and all(n.above is node for n in items):level,at=node,0
    else:
        edge=(high-low)*.25
        after=y<low+edge
        if low+edge<=y<=high-edge or after and node.open:
            view.drop_folder=node.uid if not after else None
            level,at=node,0 if after else len(node.kids)
            if not after and all(n.folder is node and not n.above for n in items):return None,low
    if level is None:
        # Parenting is animation data: only the parent column changes it.
        while node.above and any(n.above is not node.above for n in items):node,after=node.above,True
        level=node.above or node.folder
        at=level.kids.index(node)+after
        col=node.col if node.ob else node.home
        if after:
            ids={n.uid for n in node.walk()}
            low=min([l for u,(l,_) in spots.items() if u in ids] or [low])
    else:col=level.col if not level.ob else level.kids[0].col
    if not level.ob and any(n.above and n.col==col for n in items):
        view.drop_folder=-1  # No insertion line.
        view.drop_label='有父级的图层请先解除父级'
        return None,low
    folder=level if not level.ob else level.folder
    if any(n.folder is not folder for n in items):
        view.drop_label='移入 '+folder.name if folder.uid else '移出分组'
    seq=spliced(level,items,at)
    moved=carry(items,col)
    if not moved and seq==[k.uid for k in level.kids]:return None,low if after else high
    return (moved,cid(col),seq,folder.uid),low if after or view.drop_folder else high


def create(ctx,names):
    root=display(ctx)
    items=tops([n for n in root.walk() if n.ob and n.name in names])
    if not items:raise ValueError('请先选择图层')
    check(items)
    homes={id(n.folder):n.folder for n in items}
    parent=homes.popitem()[1] if len(homes)==1 else root
    # Take the place of the first layer when it sits directly in that folder.
    first=next((n for n in items if n.folder is parent and not n.above),None)
    holder=first.col if first else parent.col
    writable(holder)
    custom(ctx.scene)
    number=1
    while f'分组 {number}' in bpy.data.collections:number+=1
    col=bpy.data.collections.new(f'分组 {number}')
    holder.children.link(col)
    ctx.view_layer.update()
    uids=[]
    for kid in parent.kids:
        if kid is first:uids.append(col.session_uid)
        if kid not in items:uids.append(kid.uid)
    place(ctx,[(carry(items,col),col.session_uid,[n.uid for n in items]),([],ROOT,uids)])
    return col


def take_out(ctx,names):
    root=display(ctx)
    items=tops([n for n in root.walk() if n.ob and n.name in names and n.folder is not root])
    if not items:raise ValueError('所选图层不在分组里')
    check(items)
    jobs=[]
    for folder in {id(n.folder):n.folder for n in items}.values():
        moving=[n for n in items if n.folder is folder]
        jobs.append((carry(moving,folder.home),cid(folder.home),
                     spliced(folder.folder,moving,folder.folder.kids.index(folder)+1)))
    place(ctx,jobs)
    return [n.name for n in items]


def check_sole(folder):
    col=folder.col
    writable(col)
    writable(folder.home)
    if any(ob.instance_collection==col for ob in bpy.data.objects):
        raise ValueError('这个分组正被实例引用，请先单独处理')
    holders=[c for c in bpy.data.collections if col.name in c.children and c.children[col.name]==col]
    holders+=[s for s in bpy.data.scenes if col.name in s.collection.children and s.collection.children[col.name]==col]
    if len(holders)>1:raise ValueError('这个分组被多处使用，请先单独处理')


def dissolve(ctx,folder):
    check_sole(folder)
    custom(ctx.scene)
    col,home=folder.col,folder.home
    kids=folder.folder.kids
    at=kids.index(folder)
    uids=[k.uid for k in kids[:at]+folder.kids+kids[at+1:]]
    for ob in list(col.objects):
        if ob.name not in home.objects:home.objects.link(ob)
    for child in list(col.children):
        if child.name not in home.children:home.children.link(child)
    bpy.data.collections.remove(col)
    ctx.view_layer.update()
    permute(ctx.scene,uids)


def finish(view,label):
    global stale
    stale=True
    bpy.ops.ed.undo_push(message='PotatoKey · '+label)
    view.native_selection=view.selection_state(bpy.context)
    view.redraw_views()


def select(view,ctx,folder,add=False,toggle=False):
    names=[n for n in folder.names() if not ctx.view_layer.objects[n].pm_lock]
    chosen=set(names)
    if toggle and chosen and chosen<=set(view.layers):names=[n for n in view.layers if n not in chosen]
    elif toggle:names=[n for n in view.layers if n not in chosen]+names
    elif add and (view.layers or view.obj):return extend(view,ctx,names)
    view.apply_layer_selection(ctx,names)
    view.anchor_rows=tuple(n for n in folder.names() if n in chosen and n in view.layers)


def extend(view,ctx,names,toggle=False):
    """Shift: every row from the last plain click to this one, whole folders included."""
    at={n:i for i,n in enumerate(view.filtered_layers)}
    held=view.anchor_rows
    single=view.range_anchor if view.range_anchor in view.layers else next((n for n in reversed(view.layers) if n in at),view.obj)
    anchor=[n for n in held or (single,) if n in at]
    names=[n for n in names if n in at]
    if not names:return
    spots=[at[n] for n in (*anchor,*names)]
    rows=[n for n in list(at)[min(spots):max(spots)+1] if n in names or not ctx.view_layer.objects[n].pm_lock]
    # The clicked end becomes the active layer, as with a layer range.
    if anchor and at[names[0]]<at[anchor[0]]:rows.reverse()
    if toggle:rows=[n for n in view.layers if n not in set(rows)]+rows
    view.apply_layer_selection(ctx,rows)
    view.range_anchor=single if single in rows else rows[-1]
    view.anchor_rows=held


def fold(view,folder,state):
    view.folds[folder.uid]=state
    if not state:
        # Really collapse, including rows kept visible by selection or U.
        names=set(folder.names())-{folder.name if folder.ob else None}
        view.peek-=names
        view.pinned-=names


def fold_all(view,ctx,state):
    for uid in view.folder_open:view.folds[uid]=state
    if not state:
        view.peek.clear()
        view.pinned.clear()
    view.scroll=0


def press(view,ctx,e,args,x,y):
    """Handle a click on a folder row."""
    op,uid=args
    # The list's own filter applies, so hidden layers are never swept along.
    folder=next((n for n in current(view,ctx).walk() if n.uid==uid),None)
    if not folder:return
    names=folder.names()
    if op=='folder_focus':
        view.isolated=ROOT
        return
    if op=='folder_fold':
        if view.search or uid==view.isolated:return
        fold(view,folder,not view.folder_open.get(uid,False))
        return
    if op=='folder_eye':
        folder.layer.hide_viewport=not folder.layer.hide_viewport
        finish(view,'分组显示')
        return
    if op=='folder_lock':
        editable=[n for n in names if ctx.view_layer.objects[n].is_editable]
        if editable:view.layer_edit('layers_lock',editable[0],value=json.dumps(editable))
        return
    if op=='folder_shy':
        members=[ctx.view_layer.objects[n] for n in names]
        editable=[ob.name for ob in members if ob.is_editable]
        if editable:
            view.layer_edit('layers_shy',editable[0],value=json.dumps(editable),delta=int(not all(ob.pm_shy for ob in members if ob.is_editable)))
            if view.hide_shy:view.filter_shy(ctx)
        return
    if op=='folder_solo':
        if ctx.mode!='OBJECT':
            view.report({'INFO'},'请在物体模式切换独显')
            return
        ids={ctx.view_layer.objects[n].session_uid for n in names}
        chosen=ids if e.alt else view.solo-ids if ids<=view.solo else view.solo|ids
        if chosen:view.apply_solo(ctx,chosen)
        elif view.solo:view.end_solo()
        return
    if folder.ob:return
    if op=='folder_strip':
        view.last_name_click=('',0.,0.,0.)
        select(view,ctx,folder,e.shift,e.ctrl)
        return
    import time
    prior,stamp,px,py=view.last_name_click
    now=time.monotonic()
    token=('folder',uid)
    if not (e.shift or e.ctrl) and (e.value=='DOUBLE_CLICK' or (prior==token and abs(x-px)<5 and abs(y-py)<5
            and now-stamp<ctx.preferences.inputs.mouse_double_click_time*.001)):
        rename(view,folder)
        return
    view.last_name_click=(token,now,x,y)
    select(view,ctx,folder,e.shift,e.ctrl)


def rename(view,folder):
    try:writable(folder.col)
    except ValueError as exc:
        view.report({'WARNING'},str(exc))
        return
    name=folder.col.name
    view.renaming=SimpleNamespace(text=name,uid=folder.uid,original=name,cursor=len(name),anchor=0,start=0,
                                  invalid=False,rect=None,token=('folder',name,''))
    view.last_name_click=('',0.,0.,0.)
    view.area.tag_redraw()


def menu(view,ctx,uid):
    opened=view.folder_open.get(uid,False)
    def draw(menu,context):
        def item(label,cmd):menu.layout.operator('pm.command',text=label).cmd=cmd
        item('选中组内图层',f'folder:select:{uid}')
        item('收起分组' if opened else '展开分组',f'folder:fold:{uid}')
        item('重命名…',f'folder:rename:{uid}')
        menu.layout.separator()
        if view.isolated==uid:item('显示全部图层','folder:unfocus')
        else:item('只看这个分组',f'folder:focus:{uid}')
        item('转为合成',f'folder:comp:{uid}')
        item('解散分组',f'folder:dissolve:{uid}')
        menu.layout.separator()
        item('展开全部分组','folder:open_all')
        item('收起全部分组','folder:close_all')
    view.set_divider_cursor(False)
    view.open_menu(draw)


def unavailable(view,ctx,cmd):
    """Reason text for a greyed menu entry, or None."""
    action,_,uid=cmd.partition(':')
    if action in ('new','out','dissolve','comp','restore') and (ctx.mode!='OBJECT' or ctx.screen.is_animation_playing or view.drag):
        return '请停止播放并回到物体模式'
    if action=='new' and not view.layers:return '请先选择图层'
    if action=='out' and not any(view.containers.get(n) for n in view.layers):return '所选图层不在分组里'
    if action in ('comp','restore') and (view.solo or any(space.local_view for _,space in view.solo_areas())):
        return '请先退出独显或局部视图'
    if action=='restore':comps.check_restore(ctx.scene.objects.get(view.obj))
    if action in ('dissolve','comp'):
        folder=find(ctx,int(uid))
        if not folder:return '分组已变更'
        if action=='dissolve':check_sole(folder)
        else:comps.check_group(ctx,folder)


def command(view,ctx,cmd):
    action,_,uid=cmd.partition(':')
    try:
        if action=='new':
            names=view.targets(ctx,view.layers[-1])
            col=create(ctx,names)
            view.peek-=set(names)
            finish(view,'新建分组')
            view.say('已编入 '+col.name)
            return
        if action=='out':
            names=[n for n in view.targets(ctx,view.layers[-1]) if view.containers.get(n)]
            view.peek|=set(take_out(ctx,names))
            view.reveal=True
            finish(view,'移出分组')
            return
        if action=='unfocus':
            view.isolated=ROOT
            view.area.tag_redraw()
            return
        if action in ('comp','restore'):
            reason=unavailable(view,ctx,cmd)
            if reason:raise ValueError(reason)
        if action=='restore':
            col=comps.to_group(ctx,ctx.scene.objects[view.obj])
            view.layers,view.obj=[],''
            finish(view,'还原为分组')
            view.say('已还原为分组 '+col.name)
            return
        if action in ('open_all','close_all'):
            fold_all(view,ctx,action=='open_all')
            return
        folder=next((n for n in current(view,ctx).walk() if n.uid==int(uid)),None)
        if not folder:raise ValueError('分组已变更')
        if action=='select':select(view,ctx,folder)
        elif action=='fold':fold(view,folder,not view.folder_open.get(folder.uid,False))
        elif action=='rename':rename(view,folder)
        elif action=='dissolve':
            dissolve(ctx,folder)
            finish(view,'解散分组')
        elif action=='focus':
            view.isolated=folder.uid
            view.scroll=0
            view.area.tag_redraw()
        elif action=='comp':
            layer=comps.from_group(ctx,folder)
            view.isolated=ROOT
            view.search=''
            view.apply_layer_selection(ctx,[layer.name])
            view.reveal=True
            finish(view,'转为合成')
            view.say('已转为合成 '+layer.name)
    except (ValueError,RuntimeError) as exc:
        view.report({'WARNING'},str(exc))
        view.say(str(exc))


# Blender 5.3 numbers the targets inside an object's Drivers entry as if they were
# list entries of their own. The Outliner sorts correctly, then overwrites the place
# of every layer some driver reads (opacity, spatial paths, links) while drawing.
# So keep the numbers from before that, and put them back without another redraw.
SLOTS='sort_index','parented_sort_index'
places={}
healer=None

def numbers(col):
    n=len(col.objects)
    uids=array('i',[0])*n
    col.objects.foreach_get('session_uid',uids)
    rows=[]
    for name in SLOTS:
        rows.append(array('i',[0])*n)
        col.collection_objects.foreach_get(name,rows[-1])
    return uids,rows

def remember(scene):
    places.clear()
    if scene:places.update((c.session_uid,numbers(c)) for c in [scene.collection,*scene.collection.children_recursive])

def driven(ids):
    """Of these objects, the ones any object, its data, material or nodes has a driver on."""
    wanted=set(ids)
    found=set()
    done=set()
    def scan(owner):
        if not owner or owner.session_uid in done:return
        done.add(owner.session_uid)
        ad=owner.animation_data
        for fc in ad.drivers if ad else ():
            for var in fc.driver.variables:
                for target in var.targets:
                    if target.id and target.id.session_uid in wanted:found.add(target.id.session_uid)
        scan(getattr(owner,'node_tree',None))
    for ob in bpy.context.scene.objects:
        scan(ob)
        if ob.data:
            scan(ob.data)
            scan(getattr(ob.data,'shape_keys',None))
        for slot in ob.material_slots:scan(slot.material)
        if len(found)==len(wanted):break
    return found

def heal():
    scene=bpy.context.scene
    hurt=[]
    for col in [scene.collection,*scene.collection.children_recursive]:
        old=places.get(col.session_uid)
        if not old:continue
        uids,rows=numbers(col)
        if rows==old[1] and uids==old[0]:continue
        before={u:k for k,u in enumerate(old[0])}
        for name,row,was in zip(SLOTS,rows,old[1]):
            bad=[(i,u,was[before[u]]) for i,u in enumerate(uids) if u in before and was[before[u]]>=0 and row[i]!=was[before[u]]]
            if bad:hurt.append((col,name,row,bad))
    if hurt:
        ids=driven(u for *_,bad in hurt for _,u,_ in bad)
        for col,name,row,bad in hurt:
            bad=[r for r in bad if r[1] in ids]
            if not bad or not (col.is_editable or col.is_embedded_data):continue
            for i,_,value in bad:row[i]=value
            col.collection_objects.foreach_set(name,row)
    remember(scene)


@bpy.app.handlers.persistent
def changed(scene=None,graph=None,*_):
    global stale
    stale=True
    if graph is None or any(isinstance(u.id,(bpy.types.Scene,bpy.types.Collection)) for u in graph.updates):
        remember(scene if isinstance(scene,bpy.types.Scene) else bpy.context.scene)


def register():
    global healer
    if SLOTS[0] in bpy.types.CollectionObject.bl_rna.properties:
        healer=bpy.types.SpaceOutliner.draw_handler_add(heal,(),'WINDOW','POST_PIXEL')
    for handlers in (bpy.app.handlers.depsgraph_update_post,bpy.app.handlers.undo_post,
                     bpy.app.handlers.redo_post,bpy.app.handlers.load_post):
        handlers.append(changed)


def unregister():
    global healer
    if healer:bpy.types.SpaceOutliner.draw_handler_remove(healer,'WINDOW')
    healer=None
    places.clear()
    for handlers in (bpy.app.handlers.depsgraph_update_post,bpy.app.handlers.undo_post,
                     bpy.app.handlers.redo_post,bpy.app.handlers.load_post):
        if changed in handlers:handlers.remove(changed)

"""PotatoKey copies of Blender's Timeline menus, shown in PotatoKey's language.

Each copy runs Blender's own draw function on a layout that swaps display text.
The native classes, the interface language and the translation tables are untouched.
"""
import bpy

from . import language

ZH=dict(line.split('|',1) for line in """
Lock Markers|锁定标记
Jump to Previous Marker|跳到上一个标记
Jump to Next Marker|跳到下一个标记
Bind Camera to Markers|绑定摄像机到标记
Select|选择
All|全选
None|全不选
Invert|反选
Before Current Frame|当前帧之前
After Current Frame|当前帧之后
Move Marker|移动标记
Rename Marker|重命名标记
Delete Marker|删除标记
Duplicate Marker to Scene|复制标记到场景
Duplicate Marker to Scene...|复制标记到场景…
Duplicate Marker|复制标记
Add Marker|添加标记
Sync Markers|同步标记
Show Pose Markers|显示姿态标记
Convert to Pose Markers|转换为姿态标记
Marker Name|标记名称
Markers are locked|标记已锁定
No active marker|没有选中的标记
Timeline|时间线
Sync|同步
Play Every Frame|逐帧播放
Frame Dropping|丢帧保速
Sync to Audio|与音频同步
Playback|播放
Limit to Frame Range|限制在帧范围内
Allow Preroll|允许预卷
Follow Current Frame|跟随当前帧
Loop|循环
Infinite|无限循环
Stop at End Frame|停在结束帧
Stop at Start Frame|停在开始帧
Restore Frame|回到播放前的帧
Bounce|往返
Show|显示
Subframes|子帧
Audio|音频
Play Audio|播放音频
Scrubbing|拖动时播放
Editors|编辑器
Play In|播放范围
Active Editor|当前编辑器
3D Viewport|三维视图
Animation Editors|动画编辑器
Image Editor|图像编辑器
Properties and Sidebars|属性和侧栏
Movie Clip Editor|影片剪辑编辑器
Node Editors|节点编辑器
Video Sequencer|视频序列编辑器
Spreadsheet|电子表格
Set Start Frame|设为开始帧
Set End Frame|设为结束帧
Keyframing|关键帧设置
New Keyframes|新关键帧类型
Cycle Aware|循环感知
Keyframe|关键帧
Breakdown|中间帧
Moving Hold|移动保持
Extreme|极端帧
Jitter|抖动
Generated|自动生成
Auto Keying|自动关键帧
Mode|模式
Add & Replace|添加并替换
Replace|仅替换
Only Active Keying Set|仅活动键控集
Layered Recording|分层录制
Wrap Timeline Navigation|首尾循环跳转
Jump Unit|跳转单位
Frame|帧
Second|秒
Delta|跳转量
""".strip().splitlines())

SWAP={'NLA_MT_marker_select':'PM_MT_marker_select','TOPBAR_PT_name_marker':'PM_PT_name_marker'}
CHOICES={'sync_mode':'PM_MT_sync_mode','playback_loop_mode':'PM_MT_loop_mode','keyframe_type':'PM_MT_key_type'}


def words(text):
    """Display arguments for one native English string."""
    if not text:return dict(text=text)
    code=language.current(bpy.context)
    if code=='EN':return dict(text=text,translate=False)
    if code=='SPUD':return dict(text='🥔',translate=False)
    # Unknown text, for example from another add-on, keeps Blender's own behaviour.
    return dict(text=ZH[text],translate=False) if text in ZH else dict(text=text)


class _Call:
    """Properties of wm.call_panel: open the PotatoKey copy of a known panel."""
    def __init__(self,props):object.__setattr__(self,'_props',props)
    def __getattr__(self,name):return getattr(self._props,name)
    def __setattr__(self,name,value):
        setattr(self._props,name,SWAP.get(value,value) if name=='name' else value)


class Layout:
    """UILayout stand-in. Only text changes; identifiers and values pass through."""
    def __init__(self,layout):object.__setattr__(self,'_ui',layout)
    def __setattr__(self,name,value):setattr(self._ui,name,value)

    def __getattr__(self,name):
        value=getattr(self._ui,name)
        if not callable(value):return value
        def call(*args,**kw):
            if 'translate' not in kw:
                if kw.get('text'):kw.update(words(kw['text']))
                if kw.get('heading'):
                    shown=words(kw['heading'])
                    kw['heading']=shown.pop('text')
                    kw.update(shown)
            result=value(*args,**kw)
            if isinstance(result,bpy.types.UILayout):return Layout(result)
            if isinstance(result,tuple):
                return tuple(Layout(v) if isinstance(v,bpy.types.UILayout) else v for v in result)
            return result
        return call

    def prop(self,data,name,**kw):
        rna=data.bl_rna.properties[name]
        text=kw.get('text')
        if text is None:text=rna.name
        if text and rna.type=='ENUM' and (kw.get('expand') or name in CHOICES):
            return self._choice(data,rna,text,kw.get('expand'))
        if 'translate' not in kw:kw.update(words(text))
        return self._ui.prop(data,name,**kw)

    def _choice(self,data,rna,text,expand):
        # Blender draws enum item names itself, so list them with explicit text.
        split=self._ui.split(factor=.4)
        split.use_property_split=False
        label=split.row()
        label.alignment='RIGHT'
        label.label(**words(text))
        row=split.row(align=True)
        if expand:
            for item in rna.enum_items:row.prop_enum(data,rna.identifier,item.identifier,**words(item.name))
        else:
            item=rna.enum_items[getattr(data,rna.identifier)]
            row.menu(CHOICES[rna.identifier],**words(item.name))

    def operator(self,idname,**kw):
        if kw.get('text') is None:
            module,name=idname.split('.')
            kw['text']=getattr(getattr(bpy.ops,module),name).get_rna_type().name
        if 'translate' not in kw:kw.update(words(kw['text']))
        props=self._ui.operator(idname,**kw)
        return _Call(props) if idname=='wm.call_panel' else props

    def menu(self,name,**kw):
        if kw.get('text') is None:
            cls=getattr(bpy.types,name,None)
            if cls:kw['text']=cls.bl_label
        if 'translate' not in kw and 'text' in kw:kw.update(words(kw['text']))
        self._ui.menu(SWAP.get(name,name),**kw)


class _Native:
    """The self a native draw function sees: its own class, plus our layout."""
    def __init__(self,cls,layout):self._cls,self.layout=cls,Layout(layout)
    def __getattr__(self,name):return getattr(self._cls,name)


def _draw(self,ctx):
    # Looked up on every draw, so entries other add-ons append are kept.
    cls=getattr(bpy.types,self.native)
    cls.draw(_Native(cls,self.layout),ctx)


def _menu(name,native,label):
    return type(name,(bpy.types.Menu,),dict(bl_idname=name,bl_label=label,native=native,draw=_draw,__module__=__name__))


def _panel(name,native,label,width,**extra):
    return type(name,(bpy.types.Panel,),dict(bl_idname=name,bl_label=label,bl_space_type='DOPESHEET_EDITOR',
        bl_region_type='HEADER',bl_ui_units_x=width,native=native,draw=_draw,__module__=__name__,**extra))


def _keying(self,ctx):
    for native,title in (('TIME_PT_keyframing_settings','Keyframing'),('TIME_PT_auto_keyframing','Auto Keying')):
        cls=getattr(bpy.types,native)
        head,body=self.layout.panel('PM_'+native)
        head.label(**words(title))
        if body:cls.draw(_Native(cls,body),ctx)


def _choices(name,owner,prop):
    def draw(self,ctx):
        data=owner(ctx)
        for item in data.bl_rna.properties[prop].enum_items:
            self.layout.prop_enum(data,prop,item.identifier,icon=item.icon,**words(item.name))
    return type(name,(bpy.types.Menu,),dict(bl_idname=name,bl_label='',draw=draw,__module__=__name__))


PM_PT_keyframing=_panel('PM_PT_keyframing','TIME_PT_keyframing','关键帧设置',13)
PM_PT_keyframing.draw=_keying

class PM_PT_frame_range(bpy.types.Panel):
    bl_space_type='DOPESHEET_EDITOR'
    bl_region_type='HEADER'
    bl_label='Frame Range'
    bl_ui_units_x=12

    def draw(self,ctx):
        scene=ctx.scene
        layout=self.layout
        layout.prop(scene,'use_preview_range',text=language.native('预览范围'),translate=False)
        prefix='frame_preview_' if scene.use_preview_range else 'frame_'
        for key,label in (('start','开始'),('end','结束')):
            layout.prop(scene,prefix+key,text=language.native(label),translate=False)


CLASSES=(
    PM_PT_frame_range,
    _choices('PM_MT_sync_mode',lambda ctx:ctx.scene,'sync_mode'),
    _choices('PM_MT_loop_mode',lambda ctx:ctx.scene,'playback_loop_mode'),
    _choices('PM_MT_key_type',lambda ctx:ctx.scene.tool_settings,'keyframe_type'),
    _menu('PM_MT_marker_select','NLA_MT_marker_select','选择'),
    _menu('PM_MT_marker','DOPESHEET_MT_marker','标记'),
    _panel('PM_PT_name_marker','TOPBAR_PT_name_marker','重命名标记',14),
    _panel('PM_PT_playback','TIME_PT_playback','播放',13),
    _panel('PM_PT_playback_options','TIME_PT_playback_options','播放选项',14,bl_options={'HIDE_HEADER'}),
    PM_PT_keyframing,
)


def register():
    for cls in CLASSES:bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):bpy.utils.unregister_class(cls)

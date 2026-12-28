// 安装界面的素材，全部用宣传片（时停变身 v10）自己的画法。界面 768×480，这里的坐标是界面 ×2.5。
// 每张图：[名字, x0, y0, 宽, 高, 倍率, 画法]，倍率 .8 = 界面的两倍精度。
window.onerror=(m,f,l,cc,e)=>{fetch('/err',{method:'POST',body:m+' @'+l+':'+cc+' '+(e&&e.stack||'')})};window.onunhandledrejection=e=>fetch('/err',{method:'POST',body:String(e.reason&&e.reason.stack||e.reason)});
{
const LG=[[760,690,1700,-1,1],[1180,1250,1700,1,1]],PT=(eyes,o={})=>potato(960,752,.285,{er:74,dot:5,eyes,legs:LG,...o}),AR={armor:{}};
const CR8=[['O',-.30,44],['B',.30,-36],['P',-.35,38],['G',.28,-46],['Y',-.30,42],['B',.32,-44]];
const wide=(w,h,o)=>prop([[-w,-h],[w,-h],[w,h],[-w,h]],0,0,1,0,o);
const KEYS={a:[230,66,T2],b:[165,56,{cols:['#8d8f9b','#6e707a','#33353d',BK],face:'#4a4c55',face2:'#3a3c44',bev:.2}]};
const key=(n,dn)=>()=>{const[w,h,o]=KEYS[n],d=n=='a'?30:22;x.save();x.translate(0,dn?d*.72:0);wide(w,h,{...o,bev:n=='a'?17:12,dx:0,dy:dn?d*.28:d,dot:9});x.restore()};
const strip=(lit)=>()=>{F([[0,0],[1920,0],[1920,44],[0,44]],lit?'#0f5a14':'#20222a');F([[0,0],[1920,0],[1920,6],[0,6]],lit?'#2BFA14':'#8d8f9b');for(let i=0;i<66;i++)F([[i*30,44],[i*30+4,44],[i*30+4,i%5?32:20],[i*30,i%5?32:20]],lit?CR:i%5?'#8d8f9b':Y)};
const icon=()=>{x.save();const r=96;x.beginPath();x.roundRect(0,0,480,480,r);x.clip();flat('#74F400');burst([240,250],26,31,['#A8F500','#C0F000','#5CFA00','#4AE400','#38D000','#2CBE00'],[20,70],[.04,.12]);burst([240,250],9,8,['#5FEBFF','#0A7CE8','#1FA800'],[60,120],[.02,.05]);glowAt(240,250,210,[[0,'#fff'],[.4,'rgba(255,255,255,.7)'],[1,'rgba(255,255,255,0)']]);x.translate(240,258);x.scale(1.06,1.06);x.translate(-960,-618);PT(0);x.restore()};
const A=[
 ['dark',0,0,1920,800,.8,()=>{dark(1330,430,1.15);al(.55,()=>burst([1330,440],38,23,['#1d1f25','#22242b','#17181c'],[330,560],[.01,.045]));seed(3);for(let i=0;i<46;i++)tri(rr(30,1890),rr(20,700),rr(4,10),pick(['#9a9ca8','#6e707a',Y,'#2BFA14']));}],
 ['rays',-300,-300,2520,1400,.8,()=>{burst([1330,440],44,23,['#5CFA00','#2CBE00','#168A08','#0f3d12','#A8F500'],[250,430],[.01,.05]);glowAt(1330,440,560,[[0,'rgba(120,255,60,.5)'],[.5,'rgba(40,220,20,.2)'],[1,'rgba(0,60,0,0)']])}],
 ['green',-670,-240,2520,1400,.8,()=>{endBg(3.3);endGlow(520)}],
 ['zaps',0,0,1920,800,.8,()=>{zap([[640,-30],[700,70],[790,50],[850,170],[900,190]],34,CR,5);zap([[1960,470],[1800,440],[1740,520],[1640,500]],52,'#FF3F9C',3);zap([[1500,-30],[1580,50],[1540,80],[1600,120]],40,'#FF3F9C',9)}],
 ['p_plain',560,390,800,400,1,()=>PT(0)],['p_blink',560,390,800,400,1,()=>PT('blink')],['p_up',560,390,800,400,1,()=>PT(0,{look:[-60,-30]})],['p_squeeze',560,390,800,400,1,()=>PT('squeeze')],
 ['p_mad',560,390,800,400,1,()=>PT('mad',AR)],['p_hero',560,390,800,400,1,()=>PT(0,AR)],['p_heroblink',560,390,800,400,1,()=>PT('blink',AR)],
 ['logo',640,20,640,300,1,()=>{KEYG(960,196,1.08);txt('P O T A T O',38,'#8A00F0',960,54)}],
 ['logo_dark',640,20,640,300,1,()=>{KEYG(960,196,1.08);txt('P O T A T O',38,CR,960,54)}],
 ...CR8.map(([c,r,dx],i)=>['crate'+i,-190,-170,380,340,.8,()=>{cbox(0,0,230,175,{r,dx,dy:44,t:.36,tp:.12,ht:1},c);blur(18,.8,()=>F([[0,-56],[44,0],[0,56],[-44,0]],'#FFC400'));GEM(0,0,40,r*.5)}]),
 ...RW.map((r,i)=>['bar'+i,r[0]-24,r[2]-52,r[1]-r[0]+48,120,.96,()=>{const m=mid6(i);bar6(i,m[0],m[1],1,0,{})}]),
 ...RW.map((r,i)=>['slot'+i,r[0]-24,r[2]-52,r[1]-r[0]+48,120,.96,()=>slot6(i,0)]),
 ['ruler',0,0,1920,44,.8,strip(0)],['ruler_lit',0,0,1920,44,.8,strip(1)],
 ['head',-50,-50,100,520,.8,()=>head6(0,0,450,1.15)],
 ['spark',-200,-200,400,400,.8,()=>spark(0,0,180,11,4)],
 ['key_a',-260,-90,520,200,.8,key('a',0)],['key_a_dn',-260,-90,520,200,.8,key('a',1)],
 ['key_b',-190,-80,380,170,.8,key('b',0)],['key_b_dn',-190,-80,380,170,.8,key('b',1)],
 ['f9',-240,-240,480,480,.8,()=>prop(KEYC,0,0,120,-.30,{...T2,bev:.26,dx:54,dy:58,kx:.10,ky:.12,dot:11,side:[O,BL,BK],on:()=>txt('F9',1.15,CR)})],
 ['hour',-240,-240,480,480,.8,()=>prop(HOU,0,0,115,.32,{...T1,cols:[CR,Y,O,BL],face:'#FF8A00',dx:-48,dy:42,kx:-.1,ky:.08,dot:11,hi:Y})],
 ['dia',-110,-110,220,220,.8,()=>prop(DIA,0,0,56,.25,{...T1,dx:16,dy:24,dot:6})],['dia_b',-110,-110,220,220,.8,()=>prop(DIA,0,0,56,-.25,{...T4,dx:16,dy:24,dot:6})],
 ...[256,128,64,48,32,24,16].map(n=>['icon'+n,0,0,480,480,n/480,icon]),
];
(async()=>{await document.fonts.ready;for(const[n,x0,y0,w,h,q,f]of A){const m=document.createElement('canvas');m.width=Math.round(w*q);m.height=Math.round(h*q);const o=x;x=m.getContext('2d');x.scale(q,q);x.translate(-x0,-y0);GL=VI=0;f();x=o;const b=await new Promise(r=>m.toBlob(r,'image/png'));await fetch('/'+n,{method:'POST',body:b})}await fetch('/done',{method:'POST',body:'{}'})})();
}
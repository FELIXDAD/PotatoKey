// PotatoKey 安装界面：宣传片《时停变身》的那条时间线。
// 待安装 = 时间停住，图层还在箱子里；安装 = 播放头往前走，图层一条条落位；装完 = 变身，荧光绿爆开。
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Shell;
using System.Windows.Threading;
using Path = System.Windows.Shapes.Path;

[assembly: AssemblyTitle("PotatoKey Setup")]
[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8", FrameworkDisplayName = ".NET Framework 4.8")]

static class Program
{
    [STAThread]
    static int Main(string[] args)
    {
        bool remove = args.Contains("/uninstall"), only;
        using (new Mutex(true, "PotatoKey-Setup" + (Core.Testing ? Process.GetCurrentProcess().Id.ToString() : ""), out only))
        {
            if (!only) return 3;
            if (args.Contains("/silent")) return Silent(remove);
            var app = new Application();
            app.DispatcherUnhandledException += (s, e) => Core.Log("界面错误：" + e.Exception);
            app.Run(new Setup(remove));
            return 0;
        }
    }

    // 批量部署和自动测试用：成功 0，失败 1，Blender 开着 2，装好但要手动勾选 4
    static int Silent(bool remove)
    {
        try
        {
            List<Target> all = Core.Detect();
            if (Core.Running()) return 2;
            if (remove) { Core.Uninstall(Core.Installed(all), (p, t) => { }); Core.RemoveSelf(); return 0; }
            if (all.Count == 0) return 1;
            Core.Install(all, (p, t) => { });
            return all.All(t => t.Enabled) ? 0 : 4;
        }
        catch (Exception) { return 1; }
    }
}

static class Art
{
    static readonly Dictionary<string, BitmapSource> cache = new Dictionary<string, BitmapSource>();
    public static BitmapSource Get(string name)
    {
        BitmapSource b;
        if (cache.TryGetValue(name, out b)) return b;
        using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream(name + ".png"))
            b = BitmapFrame.Create(s, BitmapCreateOptions.None, BitmapCacheOption.OnLoad);
        b.Freeze();
        return cache[name] = b;
    }
}

// 一张贴图：中心点定位，可以缩放、转、移动
class Sprite : Image
{
    public readonly ScaleTransform Size = new ScaleTransform(1, 1);
    public readonly RotateTransform Turn = new RotateTransform();
    public readonly TranslateTransform Move = new TranslateTransform();
    public readonly double X, Y;
    public Sprite(string name, double x, double y, double w, double h, double ox = .5, double oy = .5)
    {
        Source = Art.Get(name); Width = w; Height = h; Stretch = Stretch.Fill; X = x; Y = y;
        IsHitTestVisible = false;
        Canvas.SetLeft(this, x); Canvas.SetTop(this, y);
        RenderTransformOrigin = new Point(ox, oy);
        RenderTransform = new TransformGroup { Children = { Size, Turn, Move } };
        RenderOptions.SetBitmapScalingMode(this, BitmapScalingMode.HighQuality);
    }
    // 素材坐标 = 界面 × 2.5
    public static Sprite At(string name, double cx, double cy, double w, double h) { return new Sprite(name, cx - w / 2, cy - h / 2, w, h); }
}

// 键帽按钮：按下去真的会陷下去
class KeyButton : Button
{
    readonly Image face;
    readonly TextBlock text;
    readonly string art;
    readonly double sink;
    public KeyButton(string label, bool main)
    {
        art = main ? "key_a" : "key_b"; sink = main ? 8.6 : 6.3;
        Width = main ? 208 : 152; Height = main ? 80 : 68;
        face = new Image { Source = Art.Get(art), Stretch = Stretch.Fill };
        RenderOptions.SetBitmapScalingMode(face, BitmapScalingMode.HighQuality);
        text = new TextBlock { Text = label, FontSize = main ? 21 : 16, FontWeight = FontWeights.Bold, Foreground = Setup.Paint("#FFF6DC"), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 0, main ? 8 : 4) };
        var g = new Grid { Background = Brushes.Transparent };
        g.Children.Add(face); g.Children.Add(text);
        Content = g;
        Template = (ControlTemplate)System.Windows.Markup.XamlReader.Parse("<ControlTemplate xmlns='http://schemas.microsoft.com/winfx/2006/xaml/presentation' TargetType='Button'><ContentPresenter/></ControlTemplate>");
        FocusVisualStyle = Setup.Ring; Cursor = Cursors.Hand; IsDefault = main;
        RenderTransformOrigin = new Point(.5, .5); RenderTransform = new ScaleTransform(1, 1);
        MouseEnter += (s, e) => Grow(1.045); MouseLeave += (s, e) => Grow(1);
        AutomationProperties.SetName(this, label);
    }
    void Grow(double to)
    {
        foreach (var p in new[] { ScaleTransform.ScaleXProperty, ScaleTransform.ScaleYProperty }) ((ScaleTransform)RenderTransform).BeginAnimation(p, Setup.Go(to, .16, Setup.Soft));
    }
    protected override void OnIsPressedChanged(DependencyPropertyChangedEventArgs e)
    {
        base.OnIsPressedChanged(e);
        face.Source = Art.Get(IsPressed ? art + "_dn" : art);
        text.RenderTransform = new TranslateTransform(0, IsPressed ? sink : 0);
    }
}

class Setup : Window
{
    // 坐标：舞台 768×288，下面 192 高的黑带放时间线和按钮
    const double W = 768, H = 480, Ground = 288, PX = 532, From = 260, To = 742;
    static readonly double[][] Rows = { // 和片子里六条图层一一对应：起点、终点、y、关键帧
        new double[]{520,900,650,690}, new double[]{930,1400,650,1150}, new double[]{470,1080,725,560},
        new double[]{700,1330,800,980}, new double[]{1110,1450,725,1330}, new double[]{560,960,875,830} };
    static readonly double[][] Boxes = { // 箱子中心和大小，下标 = 图层
        new double[]{396,58,.62}, new double[]{478,40,.42}, new double[]{684,64,.66}, new double[]{716,176,.60}, new double[]{598,38,.44}, new double[]{374,192,.60} };
    static double RX(double u) { return 262 + (u - 450) * .4706; }
    static double RY(double v) { return 330 + (v - 650) * .4706; }

    public static readonly IEasingFunction Power = new Curve(.62, 0, .06, 1), Soft = new Curve(.28, 0, 0, 1), Fall = new PowerEase { Power = 2.4, EasingMode = EasingMode.EaseIn };
    public static readonly Style Ring = (Style)System.Windows.Markup.XamlReader.Parse("<Style xmlns='http://schemas.microsoft.com/winfx/2006/xaml/presentation'><Setter Property='Control.Template'><Setter.Value><ControlTemplate><Rectangle Margin='-1' Stroke='#2BFA14' StrokeThickness='2'/></ControlTemplate></Setter.Value></Setter></Style>");
    static readonly Brush Cream = Paint("#FFF6DC"), Grey = Paint("#B4B6C2"), Ink = Paint("#08070C"), Night = Paint("#141519");
    static readonly FontFamily Face = new FontFamily("Segoe UI, Microsoft YaHei UI");

    readonly bool removing;
    readonly Canvas root = new Canvas { Width = W, Height = H, ClipToBounds = true }, stage = new Canvas(), show = new Canvas { IsHitTestVisible = false }, words = new Canvas(), sparks = new Canvas { IsHitTestVisible = false };
    readonly TranslateTransform shake = new TranslateTransform();
    readonly Sprite rays, green, zaps, potato, logo, lit, head;
    readonly Sprite[] crates = new Sprite[6], bars = new Sprite[6], slots = new Sprite[6];
    readonly List<Sprite> props = new List<Sprite>();
    readonly Rectangle flash = new Rectangle { Width = W, Height = H, Fill = Brushes.White, Opacity = 0, IsHitTestVisible = false };
    readonly RectangleGeometry litClip = new RectangleGeometry(new Rect(0, 0, 0, 40));
    readonly Button close;
    readonly DispatcherTimer watch = new DispatcherTimer { Interval = TimeSpan.FromSeconds(1) }, blink = new DispatcherTimer();
    readonly bool moving = SystemParameters.ClientAreaAnimation;
    List<Target> targets;
    bool busy;
    Action onClose, onWatch;
    string pose = "plain";

    static string T(string zh, string en) { return Core.T(zh, en); }
    public static Brush Paint(string c) { var b = (Brush)new BrushConverter().ConvertFromString(c); b.Freeze(); return b; }
    public static DoubleAnimation Go(double to, double sec, IEasingFunction ease, double wait = 0, double? from = null)
    {
        return new DoubleAnimation { From = from, To = to, Duration = TimeSpan.FromSeconds(sec), EasingFunction = ease, BeginTime = TimeSpan.FromSeconds(wait) };
    }
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr window, int name, ref int value, int size);

    public Setup(bool remove)
    {
        removing = remove;
        Title = remove ? T("卸载 PotatoKey", "Uninstall PotatoKey") : T("安装 PotatoKey", "PotatoKey Setup");
        SizeToContent = SizeToContent.WidthAndHeight;
        WindowStyle = WindowStyle.None; ResizeMode = ResizeMode.CanMinimize;
        WindowStartupLocation = WindowStartupLocation.CenterScreen;
        Background = Ink; Foreground = Cream; FontFamily = Face;
        UseLayoutRounding = true;
        TextOptions.SetTextFormattingMode(this, TextFormattingMode.Display);
        Icon = BitmapFrame.Create(Art.Get("p_plain"));
        WindowChrome.SetWindowChrome(this, new WindowChrome { CaptionHeight = 0, GlassFrameThickness = new Thickness(1), ResizeBorderThickness = new Thickness(0), CornerRadius = new CornerRadius(0) });
        if (Core.Testing) { WindowStartupLocation = WindowStartupLocation.Manual; Left = -4000; Top = 100; ShowActivated = false; ShowInTaskbar = false; }

        stage.RenderTransform = shake;
        stage.Children.Add(new Sprite("dark", -4, 0, 776, 323));
        // 光线都从土豆身后射出来
        stage.Children.Add(rays = new Sprite("rays", -120, -120, 1008, 560, 652 / 1008.0, 296 / 560.0) { Opacity = 0 });
        stage.Children.Add(green = new Sprite("green", -120, -144, 1008, 560, 652 / 1008.0, 320 / 560.0) { Opacity = 0 });
        stage.Children.Add(zaps = new Sprite("zaps", 0, 0, 768, 320) { Opacity = 0 });
        for (int i = 0; i < 6; i++)
        {
            double[] b = Boxes[i];
            stage.Children.Add(crates[i] = Sprite.At("crate" + i, b[0], b[1], 152 * b[2], 136 * b[2]));
        }
        foreach (var p in new[] { new { n = "f9", x = 366.0, y = 70.0, s = 122.0 }, new { n = "hour", x = 706.0, y = 66.0, s = 122.0 }, new { n = "dia_b", x = 728.0, y = 196.0, s = 62.0 }, new { n = "dia", x = 342.0, y = 206.0, s = 58.0 }, new { n = "dia", x = 640.0, y = 30.0, s = 40.0 } })
        {
            Sprite s = Sprite.At(p.n, p.x, p.y, p.s, p.s);
            s.Opacity = 0; props.Add(s); stage.Children.Add(s);
        }
        // 黑带和标尺
        var band = new Rectangle { Width = W + 40, Height = 230, Fill = Ink };
        Canvas.SetLeft(band, -20); Canvas.SetTop(band, Ground);
        stage.Children.Add(band);
        stage.Children.Add(new Sprite("ruler", 0, Ground, 768, 17.6));
        stage.Children.Add(lit = new Sprite("ruler_lit", 0, Ground, 768, 17.6) { Clip = litClip });
        for (int i = 0; i < 6; i++)
        {
            double[] r = Rows[i];
            double x = RX(r[0] - 24), y = RY(r[2] - 52), w = (r[1] - r[0] + 48) * .4706, h = 120 * .4706;
            stage.Children.Add(slots[i] = new Sprite("slot" + i, x, y, w, h));
            stage.Children.Add(bars[i] = new Sprite("bar" + i, x, y, w, h) { Opacity = 0 });
        }
        stage.Children.Add(head = new Sprite("head", From - 20, Ground - 20, 40, 208) { Opacity = 0 });
        // 土豆站在标尺上，缩放以脚底为中心
        stage.Children.Add(potato = new Sprite("p_plain", PX - 200, Ground - 193, 400, 200, .5, .965));
        stage.Children.Add(sparks);
        stage.Children.Add(logo = new Sprite("logo_dark", 26, 34, 230, 108));
        root.Children.Add(stage); root.Children.Add(words); root.Children.Add(flash);

        close = new Button { Width = 40, Height = 34, Cursor = Cursors.Hand, FocusVisualStyle = Ring, Content = new Path { Data = Geometry.Parse("M1 1 12 12M12 1 1 12"), Stroke = Cream, StrokeThickness = 2.4 }, Template = (ControlTemplate)System.Windows.Markup.XamlReader.Parse("<ControlTemplate xmlns='http://schemas.microsoft.com/winfx/2006/xaml/presentation' xmlns:x='http://schemas.microsoft.com/winfx/2006/xaml' TargetType='Button'><Border x:Name='b' Background='#B008070C'><ContentPresenter HorizontalAlignment='Center' VerticalAlignment='Center'/></Border><ControlTemplate.Triggers><Trigger Property='IsMouseOver' Value='True'><Setter TargetName='b' Property='Background' Value='#FF3F9C'/></Trigger></ControlTemplate.Triggers></ControlTemplate>") };
        AutomationProperties.SetName(close, T("关闭", "Close"));
        close.Click += (s, e) => Close();
        Canvas.SetRight(close, 0); Canvas.SetTop(close, 0);
        root.Children.Add(close);
        Content = root;
        MouseLeftButtonDown += (s, e) => { if (e.ButtonState == MouseButtonState.Pressed) DragMove(); };
        // 片子里是踩下 F9 让时间继续，这里按 F9 也能开始
        KeyDown += (s, e) => { if (e.Key == Key.F9) { var b = words.Children.OfType<KeyButton>().FirstOrDefault(x => x.IsDefault && x.IsEnabled); if (b != null) b.RaiseEvent(new RoutedEventArgs(Button.ClickEvent)); } else if (e.Key == Key.Escape && close.IsVisible) Close(); };
        SourceInitialized += (s, e) => { int round = 2; try { DwmSetWindowAttribute(new WindowInteropHelper(this).Handle, 33, ref round, 4); } catch (DllNotFoundException) { } };
        Closing += (s, e) => { if (busy) e.Cancel = true; else if (onClose != null) onClose(); };
        watch.Tick += (s, e) => { if (onWatch != null) onWatch(); };
        Idle();
        targets = Core.Detect();
        if (removing) RemoveHome(); else Home();
    }

    // ---------- 动起来 ----------
    void Idle()
    {
        var r = new Random(4);
        if (moving)
        {
            for (int i = 0; i < 6; i++) Float(crates[i], 3.5 + r.NextDouble() * 2, 2.6 + r.NextDouble(), 2.5);
            foreach (Sprite p in props) Float(p, 4 + r.NextDouble() * 3, 2.2 + r.NextDouble(), 4);
            potato.Size.BeginAnimation(ScaleTransform.ScaleYProperty, new DoubleAnimation(1, .975, TimeSpan.FromSeconds(1.1)) { AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever, EasingFunction = new SineEase { EasingMode = EasingMode.EaseInOut } });
        }
        bool shut = false;
        blink.Interval = TimeSpan.FromSeconds(2.4);
        blink.Tick += (s, e) =>
        {
            shut = !shut;
            if (pose == "plain" || pose == "hero") potato.Source = Art.Get(shut ? (pose == "hero" ? "p_heroblink" : "p_blink") : "p_" + pose);
            blink.Interval = TimeSpan.FromSeconds(shut ? .11 : 1.8 + r.NextDouble() * 2.4);
        };
        blink.Start();
    }
    static void Float(Sprite s, double y, double sec, double turn)
    {
        var ease = new SineEase { EasingMode = EasingMode.EaseInOut };
        s.Move.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(-y, y, TimeSpan.FromSeconds(sec)) { AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever, EasingFunction = ease });
        s.Turn.BeginAnimation(RotateTransform.AngleProperty, new DoubleAnimation(-turn, turn, TimeSpan.FromSeconds(sec * 1.3)) { AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever, EasingFunction = ease });
    }
    void Pose(string p) { pose = p; potato.Source = Art.Get("p_" + p); }
    void Shake(double size, double sec)
    {
        if (!moving) return;
        var x = new DoubleAnimationUsingKeyFrames(); var y = new DoubleAnimationUsingKeyFrames();
        int n = (int)(sec / .033);
        for (int i = 0; i <= n; i++)
        {
            double k = size * Math.Pow(1 - i / (double)n, 2); KeyTime at = TimeSpan.FromSeconds(i * .033);
            x.KeyFrames.Add(new DiscreteDoubleKeyFrame(Math.Round(k * Math.Sin(i * 2.7)), at)); y.KeyFrames.Add(new DiscreteDoubleKeyFrame(Math.Round(k * Math.Cos(i * 3.4)), at));
        }
        shake.BeginAnimation(TranslateTransform.XProperty, x); shake.BeginAnimation(TranslateTransform.YProperty, y);
    }
    void Spark(double x, double y, double size)
    {
        Sprite s = Sprite.At("spark", x, y, size, size);
        s.Turn.Angle = (x * 7 + y * 3) % 90;
        sparks.Children.Add(s);
        DoubleAnimation a = Go(0, .24, new PowerEase { Power = 1.4, EasingMode = EasingMode.EaseIn }, 0, 1);
        a.Completed += (o, e) => sparks.Children.Remove(s);
        s.Size.BeginAnimation(ScaleTransform.ScaleXProperty, a); s.Size.BeginAnimation(ScaleTransform.ScaleYProperty, a.Clone());
    }
    static void Both(Sprite s, DoubleAnimation a) { s.Size.BeginAnimation(ScaleTransform.ScaleXProperty, a); s.Size.BeginAnimation(ScaleTransform.ScaleYProperty, a); }
    static void Fade(UIElement e, double to, double sec, double wait = 0) { e.BeginAnimation(OpacityProperty, Go(to, sec, null, wait)); }

    // 箱子炸开，图层飞下来砸进虚线框
    void Land(int i)
    {
        Sprite c = crates[i], b = bars[i];
        double bx = b.X + b.Width / 2, by = b.Y + b.Height / 2;
        const double pop = .10, fly = .30;
        DoubleAnimation up = Go(1.22, pop, Soft);
        up.Completed += (s, e) => { Both(c, Go(0, .07, null)); Spark(Boxes[i][0], Boxes[i][1], 130 * Boxes[i][2]); };
        Both(c, up);
        b.BeginAnimation(OpacityProperty, Go(1, .01, null, pop));
        Both(b, Go(1, fly, Fall, pop, .3));
        b.Turn.BeginAnimation(RotateTransform.AngleProperty, Go(0, fly, Fall, pop, Boxes[i][0] > PX ? 24 : -24));
        b.Move.BeginAnimation(TranslateTransform.XProperty, Go(0, fly, Fall, pop, Boxes[i][0] - bx));
        DoubleAnimation y = Go(0, fly, Fall, pop, Boxes[i][1] - by);
        y.Completed += (s, e) =>
        {
            slots[i].Opacity = 0;
            double[] r = Rows[i];
            Spark(RX(r[0]), RY(r[2]), 58); Spark(RX(r[1]), RY(r[2]), 58);
            Shake(4, .2);
            Hop(7);
        };
        b.Move.BeginAnimation(TranslateTransform.YProperty, y);
    }
    void Hop(double h)
    {
        if (!moving) return;
        potato.Move.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimationUsingKeyFrames { KeyFrames = { new EasingDoubleKeyFrame(-h, TimeSpan.FromSeconds(.10), new QuadraticEase()), new EasingDoubleKeyFrame(0, TimeSpan.FromSeconds(.20), new QuadraticEase { EasingMode = EasingMode.EaseIn }) } });
    }

    // 播放头跟着进度走，但保证整段能看清；真的卡在某一步时也会慢慢往前挪，不会像死机
    double shown, goal;
    readonly HashSet<int> landed = new HashSet<int>();
    Action finished;
    TimeSpan last;
    void Play()
    {
        shown = goal = 0; landed.Clear(); last = TimeSpan.Zero;
        lit.Opacity = 1;
        head.BeginAnimation(OpacityProperty, Go(1, .12, null));
        head.Move.X = 0;
        head.Move.BeginAnimation(TranslateTransform.YProperty, Go(0, .26, Soft, 0, -60));
        CompositionTarget.Rendering -= Tick; CompositionTarget.Rendering += Tick;
    }
    void Tick(object sender, EventArgs e)
    {
        TimeSpan now = ((RenderingEventArgs)e).RenderingTime;
        double dt = last == TimeSpan.Zero ? 0 : Math.Min(.1, (now - last).TotalSeconds);
        last = now;
        double speed = shown < goal ? 38 : shown < 88 ? 3 : (96 - shown) * .06;
        shown = Math.Min(100, shown + speed * dt);
        double x = (To - From) * shown / 100;
        head.Move.X = x;
        litClip.Rect = new Rect(0, 0, From + x, 40);
        for (int i = 0; i < 6; i++) if (!landed.Contains(i) && From + x > RX(Rows[i][0]) - 8) { landed.Add(i); Land(i); }
        double glow = Math.Max(0, (shown - 25) / 75);
        rays.Opacity = glow * .55; rays.Size.ScaleX = rays.Size.ScaleY = 1.5 - .5 * glow;
        if (shown < 100) return;
        litClip.Rect = new Rect(0, 0, W, 40);
        CompositionTarget.Rendering -= Tick;
        if (finished != null) finished();
    }
    void Stop() { CompositionTarget.Rendering -= Tick; finished = null; }

    // 回到“时间停住”的样子
    void Rest()
    {
        Stop();
        foreach (Sprite s in props.Concat(new[] { green, zaps, rays, head, lit }).Concat(bars)) { s.BeginAnimation(OpacityProperty, null); s.Opacity = 0; }
        for (int i = 0; i < 6; i++) { slots[i].Opacity = 1; Both(crates[i], null); crates[i].Size.ScaleX = crates[i].Size.ScaleY = 1; }
        litClip.Rect = new Rect(0, 0, 0, 40);
        logo.Source = Art.Get("logo_dark");
        Pose("plain");
    }
    // 变身
    void Burst()
    {
        flash.BeginAnimation(OpacityProperty, Go(0, .34, new QuadraticEase(), 0, .82));
        green.BeginAnimation(OpacityProperty, Go(1, .01, null));
        Both(green, Go(1, .7, Soft, 0, 1.35));
        green.Turn.BeginAnimation(RotateTransform.AngleProperty, new DoubleAnimation(-3, 0, TimeSpan.FromSeconds(1.4)) { EasingFunction = Soft });
        rays.Opacity = 0;
        Pose("mad");
        Both(potato, Go(1, .5, Soft, 0, 1.28));
        Fade(zaps, 1, .05, .12);
        for (int i = 0; i < props.Count; i++)
        {
            Sprite p = props[i];
            p.BeginAnimation(OpacityProperty, Go(1, .01, null, i * .03));
            var out_ = Go(1, .6, Soft, i * .03, .1);
            Both(p, out_);
            // 从土豆身后飞出来，落定以后接着漂
            double dx = PX - (p.X + p.Width / 2), dy = 190 - (p.Y + p.Height / 2);
            p.Move.BeginAnimation(TranslateTransform.XProperty, Go(0, .6, Soft, i * .03, dx));
            DoubleAnimation y = Go(-4, .6, Soft, i * .03, dy); Sprite me = p; double k = 2.2 + i * .3;
            y.Completed += (s, e) => { if (moving) Float(me, 4, k, 3); };
            p.Move.BeginAnimation(TranslateTransform.YProperty, y);
        }
        Fade(head, 0, .2, .1);
        logo.Source = Art.Get("logo");
        logo.BeginAnimation(OpacityProperty, Go(1, .08, null, .30, 0));
        DoubleAnimation slam = Go(1, .20, Fall, .30, 2.2);
        slam.Completed += (s, e) => { Shake(7, .32); Spark(40, 92, 90); Spark(244, 100, 90); };
        Both(logo, slam);
        Shake(9, .3);
        var calm = new DispatcherTimer { Interval = TimeSpan.FromSeconds(1.7) };
        calm.Tick += (s, e) => { calm.Stop(); if (pose == "mad") Pose("hero"); };
        calm.Start();
    }

    // ---------- 页面 ----------
    // 左上是片名和说明，左下是按钮
    void Page(bool canClose = true)
    {
        watch.Stop(); onWatch = null;
        words.Children.Clear();
        close.Visibility = canClose ? Visibility.Visible : Visibility.Hidden;
    }
    double textY;
    TextBlock Say(string text, double size, Brush color, bool bold = false, double gap = 0)
    {
        if (words.Children.Count == 0) textY = 158;
        var t = new TextBlock { Text = text, FontSize = size, Foreground = color, FontWeight = bold ? FontWeights.Bold : FontWeights.SemiBold, Width = 288, TextWrapping = TextWrapping.Wrap, LineHeight = Math.Round(size * 1.42), IsHitTestVisible = false };
        t.Measure(new Size(288, 200));
        textY += gap;
        Canvas.SetLeft(t, 32); Canvas.SetTop(t, textY);
        textY += t.DesiredSize.Height;
        words.Children.Add(t);
        return t;
    }
    KeyButton Press(string text, bool main, double x, double y, Action act)
    {
        var b = new KeyButton(text, main);
        Canvas.SetLeft(b, x); Canvas.SetTop(b, y);
        b.Click += (s, e) => act();
        words.Children.Add(b);
        return b;
    }
    // 黑带左侧的小字按钮
    void Links(double y, params object[] pairs)
    {
        var p = new StackPanel { Orientation = Orientation.Horizontal };
        for (int i = 0; i < pairs.Length; i += 2)
        {
            var act = (Action)pairs[i + 1];
            var b = new Button { Content = pairs[i], FontSize = 13, Foreground = Grey, Cursor = Cursors.Hand, FocusVisualStyle = Ring, Template = (ControlTemplate)System.Windows.Markup.XamlReader.Parse("<ControlTemplate xmlns='http://schemas.microsoft.com/winfx/2006/xaml/presentation' TargetType='Button'><Border Background='Transparent' Padding='8,5'><TextBlock Text='{TemplateBinding Content}' TextDecorations='Underline'/></Border><ControlTemplate.Triggers><Trigger Property='IsMouseOver' Value='True'><Setter Property='Foreground' Value='#2BFA14'/></Trigger></ControlTemplate.Triggers></ControlTemplate>") };
            b.Click += (s, e) => act();
            p.Children.Add(b);
        }
        Canvas.SetLeft(p, 32); Canvas.SetTop(p, y);
        words.Children.Add(p);
    }

    // ---------- 首页 ----------
    void Home()
    {
        Rest(); Page();
        Say(T("把 AE 时间线搬进 Blender", "The AE timeline, inside Blender"), 17, Cream, true);
        if (targets.Count == 0)
        {
            Say(T("没有找到 Blender 5.3 或更新的版本", "Blender 5.3 or later was not found"), 13.5, Grey, false, 6);
            Press(T("选择 Blender", "Find Blender"), true, 18, 332, Browse);
            return;
        }
        List<Target> chosen = targets.Where(t => t.Selected).ToList();
        string old = chosen.Select(t => t.Current).FirstOrDefault(v => v != "" && v != "?");
        int order = old == null ? -1 : new Version(old).CompareTo(new Version(Release.Version));
        Say(chosen.Count == 0 ? T("还没有选择 Blender", "No Blender selected")
            : order > 0 ? T("已经装了更新的版本 ", "A newer version is installed: ") + old
            : (old != null && order < 0 ? old + " → " : T("版本 ", "Version ")) + Release.Version + "  ·  Blender " + string.Join(" / ", chosen.Select(t => t.Version)), 13.5, Grey, false, 6);
        Press(old == null ? T("安装", "Install") : order == 0 ? T("重新安装", "Reinstall") : T("更新", "Update"), true, 18, 332, Start).IsEnabled = chosen.Count > 0 && order <= 0;
        var links = new List<object> { T("选择版本", "Choose version"), (Action)Choose };
        if (Core.Installed(targets).Count > 0) { links.Add(T("卸载", "Uninstall")); links.Add((Action)RemoveHome); }
        Links(424, links.ToArray());
    }

    void Browse()
    {
        var d = new Microsoft.Win32.OpenFileDialog { Filter = "Blender|blender.exe", Title = T("选择 blender.exe", "Select blender.exe") };
        if (d.ShowDialog(this) != true) return;
        Target t = null;
        try { t = Core.FromFile(d.FileName); } catch (Exception e) { Core.Log(e.Message); }
        if (t == null) { Failed(T("这个 Blender 不能用", "Not supported"), T("需要 Blender 5.3 或更新的版本", "PotatoKey needs Blender 5.3 or later"), Browse); return; }
        targets.RemoveAll(x => x.Root.Equals(t.Root, StringComparison.OrdinalIgnoreCase));
        targets.Insert(0, t);
        Home();
    }

    void Choose()
    {
        Rest(); Page();
        Say(T("安装到哪个 Blender", "Install to"), 17, Cream, true);
        foreach (Target t in targets)
        {
            Target me = t;
            var c = new CheckBox { IsChecked = t.Selected, Foreground = Cream, FontSize = 14, Cursor = Cursors.Hand, FocusVisualStyle = Ring, Content = "Blender " + t.Version + (t.Current == "" ? "" : "   " + T("已装 ", "has ") + (t.Current == "?" ? T("其他文件", "other files") : t.Current)), VerticalContentAlignment = VerticalAlignment.Center,
                Template = (ControlTemplate)System.Windows.Markup.XamlReader.Parse("<ControlTemplate xmlns='http://schemas.microsoft.com/winfx/2006/xaml/presentation' xmlns:x='http://schemas.microsoft.com/winfx/2006/xaml' TargetType='CheckBox'><StackPanel Orientation='Horizontal' Background='Transparent'><Grid Width='22' Height='22' Margin='0,2,10,2'><Path x:Name='k' Data='M11 1 21 11 11 21 1 11Z' Fill='#2A2C33' Stroke='#8D8F9B' StrokeThickness='2'/></Grid><ContentPresenter VerticalAlignment='Center'/></StackPanel><ControlTemplate.Triggers><Trigger Property='IsChecked' Value='True'><Setter TargetName='k' Property='Fill' Value='#FF8A00'/><Setter TargetName='k' Property='Stroke' Value='#FFE61A'/></Trigger></ControlTemplate.Triggers></ControlTemplate>") };
            c.Checked += (s, e) => me.Selected = true; c.Unchecked += (s, e) => me.Selected = false;
            Canvas.SetLeft(c, 32); Canvas.SetTop(c, textY + 6); textY += 28;
            words.Children.Add(c);
        }
        Press(T("好", "OK"), true, 18, 332, Home);
        Links(424, T("选择其他位置的 Blender", "Find another Blender"), (Action)Browse);
    }

    // ---------- 安装 ----------
    void Start() { WhenClosed(T("关闭后会自动开始安装", "Setup starts once it is closed"), Install); }
    void WhenClosed(string hint, Action next)
    {
        if (!Core.Running()) { next(); return; }
        Rest(); Page();
        pose = "wait"; potato.Source = Art.Get("p_blink");
        Say(T("请先保存并关闭 Blender", "Save and close Blender first"), 17, Cream, true);
        Say(hint, 13.5, Grey, false, 6);
        Press(T("返回", "Back"), false, 24, 336, () => { if (removing) RemoveHome(); else Home(); });
        onWatch = () => { if (!Core.Running()) next(); };
        watch.Start();
    }

    void Install()
    {
        List<Target> chosen = targets.Where(t => t.Selected).ToList();
        Rest(); Page(false);
        Say(T("正在安装", "Installing"), 17, Cream, true);
        TextBlock what = Say("Blender " + chosen[0].Version, 13.5, Grey, false, 6);
        Pose("up");
        busy = true;
        Task work = Task.Run(() => Core.Install(chosen, (p, t) => Dispatcher.BeginInvoke(new Action(() => { goal = Math.Max(goal, p); if (t != "") what.Text = t; }))));
        work.ContinueWith(t => Dispatcher.BeginInvoke(new Action(() => { if (t.Exception != null) { busy = false; Failed(T("没有装好", "Setup did not finish"), Reason(t.Exception.InnerException), Start); } })));
        finished = () => { busy = false; Done(chosen); };
        Play();
    }

    void Done(List<Target> chosen)
    {
        Page();
        Burst();
        Say(T("安装完成", "All set"), 22, Ink, true);
        List<Target> manual = chosen.Where(t => !t.Enabled).ToList();
        if (manual.Count > 0) Say(T("最后一步：在 Blender 的 偏好设置 › 插件 里勾选 PotatoKey", "One last step: tick PotatoKey in Preferences › Add-ons"), 14, Ink, false, 2);
        else Say(T("打开时间线编辑器，点顶部的 PotatoKey", "Open the Timeline editor and click PotatoKey at the top"), 14, Ink, false, 2);
        Target run = chosen.FirstOrDefault(t => t.Exe != null);
        if (run == null) { Press(T("完成", "Done"), true, 18, 332, Close); return; }
        Press(T("打开 Blender", "Open Blender"), true, 18, 332, () => { try { Process.Start(new ProcessStartInfo(run.Exe) { WorkingDirectory = System.IO.Path.GetDirectoryName(run.Exe) }); } catch (Exception e) { Core.Log("打开 Blender：" + e.Message); } Close(); });
        Links(424, T("完成", "Done"), (Action)Close);
    }

    static string Reason(Exception e)
    {
        string s = e is UnauthorizedAccessException ? T("文件被占用或没有权限，原来的文件没有动", "A file is in use or access was denied. Nothing was changed") : e.Message;
        return s.Length > 120 ? s.Substring(0, 120) + "…" : s;
    }
    void Failed(string title, string why, Action retry)
    {
        Rest(); Page();
        pose = "squeeze"; Pose("squeeze");
        Say(title, 17, Cream, true);
        Say(why, 13.5, Grey, false, 6);
        Press(T("重试", "Retry"), true, 18, 332, retry);
        Links(424, T("查看日志", "Open log"), (Action)(() => { try { Process.Start("notepad.exe", "\"" + Core.LogFile + "\""); } catch (Exception e) { Core.Log(e.Message); } }), T("返回", "Back"), (Action)(() => { if (removing) RemoveHome(); else Home(); }));
    }

    // ---------- 卸载 ----------
    void RemoveHome()
    {
        Rest(); Page();
        List<Target> have = Core.Installed(targets);
        if (have.Count == 0)
        {
            Say(T("没有装 PotatoKey", "PotatoKey is not installed"), 17, Cream, true);
            onClose = Core.RemoveSelf;
            Press(T("完成", "Done"), true, 18, 332, Close);
            return;
        }
        Say(T("卸载 PotatoKey？", "Uninstall PotatoKey?"), 17, Cream, true);
        Say(T("工程里的关键帧会保留", "Keyframes in your projects stay"), 13.5, Grey, false, 6);
        Press(T("卸载", "Uninstall"), true, 18, 332, () => WhenClosed(T("关闭后会自动开始卸载", "Uninstall starts once it is closed"), Remove));
        Links(424, T("取消", "Cancel"), (Action)(() => { if (removing) Close(); else Home(); }));
    }
    void Remove()
    {
        Rest(); Page(false);
        Say(T("正在卸载", "Uninstalling"), 17, Cream, true);
        busy = true;
        Task.Run(() => Core.Uninstall(Core.Installed(targets), (p, t) => { })).ContinueWith(t => Dispatcher.BeginInvoke(new Action(() =>
        {
            busy = false;
            if (t.Exception != null) { Failed(T("没有卸载完", "Uninstall did not finish"), Reason(t.Exception.InnerException), Remove); return; }
            Page();
            pose = "wait"; potato.Source = Art.Get("p_blink");
            onClose = Core.RemoveSelf;
            Say(T("已卸载", "Uninstalled"), 17, Cream, true);
            Press(T("完成", "Done"), true, 18, 332, Close);
        })));
    }
}
// 三次贝塞尔速度曲线，和 AE、网页里写法一样
class Curve : EasingFunctionBase
{
    double a, b, c, d;
    public Curve() { EasingMode = EasingMode.EaseIn; }
    public Curve(double x1, double y1, double x2, double y2) : this() { a = x1; b = y1; c = x2; d = y2; }
    static double At(double p, double q, double t) { double u = 1 - t; return 3 * u * u * t * p + 3 * u * t * t * q + t * t * t; }
    protected override double EaseInCore(double x)
    {
        double lo = 0, hi = 1;
        for (int i = 0; i < 24; i++) { double m = (lo + hi) / 2; if (At(a, c, m) < x) lo = m; else hi = m; }
        return At(b, d, (lo + hi) / 2);
    }
    protected override Freezable CreateInstanceCore() { return new Curve(); }
    protected override void CloneCore(Freezable f) { base.CloneCore(f); Copy(f); }
    protected override void CloneCurrentValueCore(Freezable f) { base.CloneCurrentValueCore(f); Copy(f); }
    protected override void GetAsFrozenCore(Freezable f) { base.GetAsFrozenCore(f); Copy(f); }
    protected override void GetCurrentValueAsFrozenCore(Freezable f) { base.GetCurrentValueAsFrozenCore(f); Copy(f); }
    void Copy(Freezable f) { var o = (Curve)f; a = o.a; b = o.b; c = o.c; d = o.d; }
}

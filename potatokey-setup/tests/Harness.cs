// 在屏幕外打开真正的安装窗口，按钮用自动化接口点，按时间点截图。只编进测试程序，不进安装包。
// Harness.exe <截图目录> <动作,动作,...>   动作：点:按钮名 | 等:毫秒 | 图:名字 | 到:文字(等这几个字出现) | 关:文件 | 开:文件
using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using System.Collections.Generic;

static class Harness
{
    static IEnumerable<DependencyObject> All(DependencyObject o)
    {
        yield return o;
        for (int i = 0; i < VisualTreeHelper.GetChildrenCount(o); i++) foreach (var c in All(VisualTreeHelper.GetChild(o, i))) yield return c;
    }
    static void Pump(int ms)
    {
        var f = new DispatcherFrame();
        var t = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(ms) };
        t.Tick += (s, e) => { t.Stop(); f.Continue = false; };
        t.Start(); Dispatcher.PushFrame(f);
    }
    static string Name(ButtonBase b) { string n = AutomationProperties.GetName(b); return n != "" ? n : Convert.ToString(b.Content); }
    static void Shot(Window w, string file)
    {
        var root = (FrameworkElement)w.Content;
        var r = new RenderTargetBitmap((int)(root.ActualWidth * 1.5), (int)(root.ActualHeight * 1.5), 144, 144, PixelFormats.Pbgra32);
        r.Render(root);
        var p = new PngBitmapEncoder(); p.Frames.Add(BitmapFrame.Create(r));
        using (var s = File.Create(file)) p.Save(s);
    }
    [STAThread]
    static int Main(string[] a)
    {
        if (!Core.Testing) return 9;
        var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };
        int bad = 0;
        app.DispatcherUnhandledException += (s, e) => { Console.WriteLine("界面错误 " + e.Exception); bad = 1; e.Handled = true; };
        Setup w; try { w = new Setup(a.Length > 2); } catch (Exception e) { for (; e != null; e = e.InnerException) Console.WriteLine(e.GetType() + " " + e.Message + "\n" + e.StackTrace); return 7; }
        bool closed = false; w.Closed += (s, e) => closed = true;
        w.Show(); Pump(500);
        foreach (string step in a[1].Split(','))
        {
            string k = step.Split(':')[0], v = step.Substring(k.Length + 1);
            if (k == "等") Pump(int.Parse(v));
            else if (k == "图") Shot(w, Path.Combine(a[0], v + ".png"));
            else if (k == "开") File.WriteAllText(v, ""); else if (k == "关") File.Delete(v);
            else if (k == "点")
            {
                ButtonBase b = All(w).OfType<ButtonBase>().FirstOrDefault(x => Name(x).StartsWith(v));
                if (b == null || !b.IsEnabled) { Console.WriteLine("没有按钮 " + v); return 5; }
                if (b is ToggleButton) ((ToggleButton)b).IsChecked = !((ToggleButton)b).IsChecked; else b.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
                Pump(60);
            }
            else if (k == "到")
            {
                DateTime end = DateTime.Now.AddSeconds(60);
                while (!All(w).OfType<TextBlock>().Any(t => t.Text.Contains(v))) { if (DateTime.Now > end) { Console.WriteLine("没等到 " + v); Shot(w, Path.Combine(a[0], "超时.png")); return 6; } Pump(40); }
            }
        }
        Console.WriteLine("文字：" + string.Join(" | ", closed ? new[] { "已关闭" } : All(w).OfType<TextBlock>().Select(t => t.Text).ToArray()));
        if (!closed) w.Close();
        return bad;
    }
}

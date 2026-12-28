// PotatoKey 安装逻辑：检测 Blender、安装、卸载。用系统自带的 csc 编译，语法限 C# 5。
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using System.Security.Cryptography;
using Microsoft.Win32;

internal class Target {
    public string Version, Exe;
    public bool Selected=true, Enabled;
    // 免安装版在程序旁边放 portable 文件夹，设置和插件都存在那里
    string Portable {get{return Exe==null?null:Path.Combine(Path.GetDirectoryName(Exe),"portable");}}
    public string Root {get{return Portable!=null&&Directory.Exists(Portable)?Portable:Path.Combine(Core.Profiles,Version);}}
    public string Addon {get{return Path.Combine(Root,@"scripts\addons\potato_motion");}}
    public string Prefs {get{return Path.Combine(Root,@"config\userpref.blend");}}
    public string Current {
        get {
            if(!Directory.Exists(Addon))return "";
            var init=Path.Combine(Addon,"__init__.py");
            if(File.Exists(init)){
                var head=String.Join(" ",File.ReadLines(init).Take(12));
                var m=Regex.Match(head,@"['""]version['""]\s*:\s*\((\d+),\s*(\d+),\s*(\d+)\)");
                if(m.Success && Regex.IsMatch(head,@"['""]name['""]\s*:\s*['""]Potato(Key| Motion|Motion)['""]"))
                    return m.Groups[1].Value+"."+m.Groups[2].Value+"."+m.Groups[3].Value;
            }
            return "?";
        }
    }
}
internal static class Core {
    // 测试时换到沙盒：目录由 APPDATA / LOCALAPPDATA 决定，注册表和“Blender 是否开着”用假的
    static readonly string Test=Environment.GetEnvironmentVariable("POTATOKEY_TEST");
    public static bool Testing {get{return !String.IsNullOrEmpty(Test);}}
    public static readonly string Profiles=Path.Combine(Environment.GetEnvironmentVariable("APPDATA"),@"Blender Foundation\Blender");
    public static readonly string Home=Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA"),"PotatoKey");
    public static readonly string LogFile=Path.Combine(Home,"setup.log");
    static readonly string Keep=Path.Combine(Home,"PotatoKey-Setup.exe");
    static readonly string UninstallKey=(Testing?@"Software\PotatoKeyTest\"+Path.GetFileName(Test):"Software")+@"\Microsoft\Windows\CurrentVersion\Uninstall\PotatoKey";
    public static void Log(string text){
        try{Directory.CreateDirectory(Home);lock(LogFile)File.AppendAllText(LogFile,DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss ")+text+"\r\n",new System.Text.UTF8Encoding(true));}
        catch(IOException){}catch(UnauthorizedAccessException){}
    }
    public static bool Chinese=System.Globalization.CultureInfo.CurrentUICulture.Name.StartsWith("zh") ||
        System.Globalization.CultureInfo.CurrentCulture.Name.StartsWith("zh");
    public static string T(string zh,string en){return Chinese?zh:en;}
    public static bool Running(){
        if(Testing)return File.Exists(Path.Combine(Test,"running"));
        var processes=Process.GetProcessesByName("blender");
        foreach(var p in processes)p.Dispose();
        return processes.Length!=0;
    }
    public static Target FromFile(string exe){
        if(String.IsNullOrEmpty(exe)||!File.Exists(exe)||!Path.GetFileName(exe).Equals("blender.exe",StringComparison.OrdinalIgnoreCase))return null;
        var v=FileVersionInfo.GetVersionInfo(exe);
        if(v.ProductName!="Blender"||new Version(v.FileMajorPart,v.FileMinorPart)<new Version(5,3))return null;
        return new Target{Version=v.FileMajorPart+"."+v.FileMinorPart,Exe=exe};
    }
    static IEnumerable<string> Directories(string path){
        try{return Directory.GetDirectories(path);}catch(IOException){return new string[0];}catch(UnauthorizedAccessException){return new string[0];}
    }
    public static List<Target> Detect(){
        var found=new Dictionary<string,Target>();
        foreach(var dir in Directories(Profiles)){
            string id=Path.GetFileName(dir);
            if(Regex.IsMatch(id,@"^\d{1,2}\.\d{1,2}$") && new Version(id)>=new Version(5,3) &&
                (Directory.Exists(Path.Combine(dir,"config"))||Directory.Exists(Path.Combine(dir,@"scripts\addons\potato_motion"))))
                found[id]=new Target{Version=id};
        }
        var folders=new HashSet<string>(Directories(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),"Blender Foundation")),StringComparer.OrdinalIgnoreCase);
        try{
            string steam=Registry.GetValue(@"HKEY_CURRENT_USER\Software\Valve\Steam","SteamPath","") as string;
            if(!String.IsNullOrEmpty(steam)){
                folders.Add(Path.Combine(steam,@"steamapps\common\Blender"));
                string libraries=Path.Combine(steam,@"steamapps\libraryfolders.vdf");
                if(File.Exists(libraries))foreach(Match m in Regex.Matches(File.ReadAllText(libraries),"\"path\"\\s*\"([^\"]+)\""))
                    folders.Add(Path.Combine(m.Groups[1].Value.Replace(@"\\",@"\"),@"steamapps\common\Blender"));
            }
            foreach(var root in new[]{Registry.CurrentUser,Registry.LocalMachine})
                using(var list=root.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall")){
                    if(list==null)continue;
                    foreach(var id in list.GetSubKeyNames())using(var k=list.OpenSubKey(id)){
                        if(k!=null && Regex.IsMatch(Convert.ToString(k.GetValue("DisplayName")),@"^Blender\b",RegexOptions.IgnoreCase)){
                            string dir=Convert.ToString(k.GetValue("InstallLocation")).Trim('"');
                            if(dir.Length>0)folders.Add(dir);
                        }
                    }
                }
            using(var k=Registry.ClassesRoot.OpenSubKey(@"blendfile\shell\open\command")){
                var m=Regex.Match(k==null?"":Convert.ToString(k.GetValue(null)),"^\"([^\"]+)\"");
                if(m.Success)folders.Add(Path.GetDirectoryName(m.Groups[1].Value));
            }
        }catch(Exception e){Log("查找 Blender："+e.Message);}
        foreach(var dir in folders)try{
            var target=FromFile(Path.GetFullPath(Path.Combine(dir,"blender.exe")));
            if(target!=null)found[target.Version]=target;
        }catch(Exception e){Log("查找 Blender："+e.Message);}
        return found.Values.OrderByDescending(x=>x.Exe!=null).ThenByDescending(x=>new Version(x.Version)).ToList();
    }
    static void Extract(string dest){
        using(var input=Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip")){
            using(var sha=SHA256.Create()){
                if(BitConverter.ToString(sha.ComputeHash(input)).Replace("-","").ToLowerInvariant()!=Release.Hash)throw new InvalidDataException("ZIP SHA-256");
            }
            input.Position=0;
            using(var zip=new ZipArchive(input,ZipArchiveMode.Read)){
                foreach(var e in zip.Entries){
                    if(!Regex.IsMatch(e.FullName,@"^potato_motion/[a-zA-Z_][a-zA-Z_0-9]*\.py$"))throw new InvalidDataException();
                    e.ExtractToFile(Path.Combine(dest,e.Name));
                }
            }
        }
    }
    static bool Configure(Target t,bool on,string backup){
        if(t.Exe==null||(!File.Exists(t.Prefs)&&Directories(Profiles).Any(d=>File.Exists(Path.Combine(d,@"config\userpref.blend")))))return false;
        string script=Path.Combine(backup,"configure.py");
        string code=@"import addon_utils, bpy, os
from pathlib import Path
name='potato_motion'
base=Path(os.environ['BLENDER_USER_RESOURCES']).resolve()
assert Path(bpy.utils.user_resource('SCRIPTS')).resolve()==base/'scripts'
assert Path(bpy.utils.user_resource('CONFIG')).resolve()==base/'config'
";
        code+=on?@"mod=addon_utils.enable(name, default_set=True, persistent=True)
assert mod and Path(mod.__file__).resolve().parent==base/'scripts'/'addons'/name
":@"if name in bpy.context.preferences.addons: addon_utils.disable(name,default_set=True)
";
        code+="assert 'FINISHED' in bpy.ops.wm.save_userpref()\n";
        File.WriteAllText(script,code);
        var psi=new ProcessStartInfo(t.Exe,"--background --disable-autoexec --python-exit-code 1 --python \""+script+"\""){
            UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=backup,WindowStyle=ProcessWindowStyle.Hidden};
        psi.EnvironmentVariables["BLENDER_USER_RESOURCES"]=t.Root;
        foreach(string k in new[]{"BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_EXTENSIONS","PYTHONPATH","PYTHONHOME"})psi.EnvironmentVariables.Remove(k);
        Directory.CreateDirectory(Path.GetDirectoryName(t.Prefs));
        if(File.Exists(t.Prefs))File.Copy(t.Prefs,Path.Combine(backup,"userpref.blend"));
        using(var p=Process.Start(psi)){
            if(!p.WaitForExit(90000)){p.Kill();p.WaitForExit();return false;}
            return p.ExitCode==0 && File.Exists(t.Prefs);
        }
    }
    public static bool Apply(Target t,bool remove,bool auto,Action<int> step){
        if(Running())throw new IOException(T("请先关闭 Blender","Close Blender first"));
        var current=t.Current;
        if(current=="?"||remove && current=="")throw new IOException(T("目标文件夹无法识别，已保留原文件","Unrecognized folder. No files changed."));
        if(!remove && current!="" && new Version(current)>new Version(Release.Version))
            throw new IOException(T("已安装的版本更新，已取消覆盖","A newer version is already installed."));
        string parent=Path.GetDirectoryName(t.Addon),work=Path.Combine(t.Root,@"scripts\.potatokey-backups",DateTime.Now.ToString("yyyyMMdd-HHmmss-")+Guid.NewGuid().ToString("N").Substring(0,8));
        string staged=Path.Combine(work,"new"),old=Path.Combine(work,"previous");
        Directory.CreateDirectory(work);
        step(15);
        if(!remove){Directory.CreateDirectory(staged);Extract(staged);}
        Directory.CreateDirectory(parent);
        step(42);
        if(Running()||current!=t.Current)throw new IOException(T("安装环境有变化，请重试","Installation changed. Please retry."));
        if(current!=""){
            if((File.GetAttributes(t.Addon)&FileAttributes.ReparsePoint)!=0)throw new IOException(T("请手动管理链接目录","Manage linked folders manually."));
            Directory.Move(t.Addon,old);
        }
        try{if(!remove)Directory.Move(staged,t.Addon);}
        catch{if(Directory.Exists(old))Directory.Move(old,t.Addon);throw;}
        step(72);
        bool enabled=false;
        if((auto||remove)&&!Running()){
            try{enabled=Configure(t,!remove,work);}
            catch(Exception ex){Log("启用插件："+ex);}
            if(!enabled&&File.Exists(Path.Combine(work,"userpref.blend"))&&!Running())
                File.Copy(Path.Combine(work,"userpref.blend"),t.Prefs,true);
        }
        try{Prune(Path.GetDirectoryName(work),remove?0:3);}catch(Exception ex){Log("清理备份："+ex.Message);}
        step(100);
        return t.Enabled=enabled;
    }
    // 只留最近几份备份；卸载时全部清掉。目录名是自己起的格式才动
    static void Prune(string folder,int keep){
        var all=Directories(folder).Where(d=>Regex.IsMatch(Path.GetFileName(d),@"^\d{8}-\d{6}-")).OrderByDescending(d=>d,StringComparer.Ordinal);
        foreach(var d in all.Skip(keep))Directory.Delete(d,true);
        if(keep==0&&!Directory.EnumerateFileSystemEntries(folder).Any())Directory.Delete(folder);
    }
    public static void Install(List<Target> targets,Action<int,string> step){
        Log("安装 "+Release.Version+"："+String.Join("、",targets.Select(t=>t.Version+(t.Current==""?"":"（原 "+t.Current+"）"))));
        try{
            for(int i=0;i<targets.Count;i++){int n=i;Apply(targets[n],false,true,p=>step((n*100+p)*96/100/targets.Count,"Blender "+targets[n].Version));}
            try{Register();}catch(Exception e){Log("登记到系统："+e.Message);}
            step(100,"");Log("安装完成"+(targets.All(t=>t.Enabled)?"":"，需要手动勾选："+String.Join("、",targets.Where(t=>!t.Enabled).Select(t=>t.Version))));
        }catch(Exception e){Log("安装失败："+e);throw;}
    }
    public static List<Target> Installed(List<Target> all){return all.Where(t=>t.Current!=""&&t.Current!="?").ToList();}
    public static void Uninstall(List<Target> targets,Action<int,string> step){
        Log("卸载："+String.Join("、",targets.Select(t=>t.Version)));
        try{
            for(int i=0;i<targets.Count;i++){int n=i;Apply(targets[n],true,false,p=>step((n*100+p)/targets.Count,"Blender "+targets[n].Version));}
            Registry.CurrentUser.DeleteSubKeyTree(UninstallKey,false);
            step(100,"");Log("卸载完成");
        }catch(Exception e){Log("卸载失败："+e);throw;}
    }
    static void Register(){
        string self=Assembly.GetExecutingAssembly().Location;
        Directory.CreateDirectory(Home);
        if(!self.Equals(Keep,StringComparison.OrdinalIgnoreCase))File.Copy(self,Keep,true);
        using(var k=Registry.CurrentUser.CreateSubKey(UninstallKey)){
            // 不写版本号：插件自己会在线更新，这里写了就会过期
            k.SetValue("DisplayName","PotatoKey for Blender");k.SetValue("Publisher","Potato Studio");k.SetValue("DisplayIcon",Keep);
            k.SetValue("UninstallString","\""+Keep+"\" /uninstall");k.SetValue("QuietUninstallString","\""+Keep+"\" /uninstall /silent");
            k.SetValue("NoModify",1,RegistryValueKind.DWord);k.SetValue("NoRepair",1,RegistryValueKind.DWord);
            k.SetValue("EstimatedSize",(int)(new FileInfo(Keep).Length/1024),RegistryValueKind.DWord);
        }
    }
    // 退出后删掉保留的安装程序；日志一起删
    public static void RemoveSelf(){
        if(!File.Exists(Keep)&&!Directory.Exists(Home))return;
        bool me=Assembly.GetExecutingAssembly().Location.Equals(Keep,StringComparison.OrdinalIgnoreCase);
        if(!me){try{File.Delete(Keep);File.Delete(LogFile);Directory.Delete(Home);}catch(IOException){}catch(UnauthorizedAccessException){}return;}
        Process.Start(new ProcessStartInfo("cmd.exe","/d /c ping -n 3 127.0.0.1 >nul & del /q \""+Keep+"\" \""+LogFile+"\" & rd \""+Home+"\""){CreateNoWindow=true,UseShellExecute=false,WorkingDirectory=Path.GetTempPath()});
    }
}

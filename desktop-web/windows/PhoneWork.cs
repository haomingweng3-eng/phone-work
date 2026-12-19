using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("Phone Work")]
[assembly: AssemblyProduct("Phone Work")]
[assembly: AssemblyVersion("1.0.0.0")]

sealed class PhoneWork : Form
{
    Uri station;
    string Home { get { return new Uri(station,"/grok/").AbsoluteUri; } }

    readonly WebView2 view = new WebView2 { Dock = DockStyle.Fill };
    readonly Dictionary<string,string> hashes = new Dictionary<string,string>(StringComparer.Ordinal);
    readonly string root = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "frontend");
    readonly Label status = new Label { Dock = DockStyle.Fill, TextAlign = ContentAlignment.MiddleCenter,
        Font = new Font("Microsoft YaHei UI", 12), Text = "正在打开 Phone Work…" };
    readonly Button retry = new Button { Text = "重新连接", Dock = DockStyle.Bottom, Height = 44, Visible = false };
    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer { Interval = 25000 };
    bool connected;

    [STAThread]
    static void Main()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        using (var gate = new Mutex(false, @"Local\PhoneWork.PrivateDesktop"))
        {
            bool acquired;
            try { acquired = gate.WaitOne(0); } catch (AbandonedMutexException) { acquired = true; }
            if (!acquired) {
                var self = System.Diagnostics.Process.GetCurrentProcess();
                foreach (var other in System.Diagnostics.Process.GetProcessesByName(self.ProcessName))
                    if (other.Id != self.Id && other.MainWindowHandle != IntPtr.Zero) {
                        if (IsIconic(other.MainWindowHandle)) ShowWindow(other.MainWindowHandle, 9);
                        SetForegroundWindow(other.MainWindowHandle);
                    }
                return;
            }
            Application.Run(new PhoneWork());
        }
    }
    [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool IsIconic(IntPtr hwnd);
    [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hwnd, int mode);
    [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr hwnd);

    [System.Runtime.InteropServices.DllImport("dwmapi.dll")]
    static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);

    protected override void OnHandleCreated(EventArgs e)
    {
        base.OnHandleCreated(e);
        int dark = 1, border = 0x121212;
        DwmSetWindowAttribute(Handle, 20, ref dark, 4);
        DwmSetWindowAttribute(Handle, 34, ref border, 4);
    }

    protected override CreateParams CreateParams {
        get {
            var p = base.CreateParams;
            p.Style &= ~0x00C00000; // WS_CAPTION: use Zivora's own top row.
            return p;
        }
    }

    PhoneWork()
    {
        Text = "Phone Work";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        BackColor = Color.FromArgb(18,18,18);
        status.ForeColor = Color.White;
        retry.BackColor = Color.White;
        StartPosition = FormStartPosition.CenterScreen;
        var area = Screen.PrimaryScreen.WorkingArea;
        var scale = Math.Min(1.6, Math.Max(1, area.Width / 1500.0));
        Size = new Size(Math.Min((int)(1280 * scale), area.Width), Math.Min((int)(840 * scale), area.Height));
        MinimumSize = new Size(860,560);
        Controls.Add(view);
        Controls.Add(status);
        Controls.Add(retry);
        status.BringToFront();
        retry.BringToFront();
        retry.Click += delegate { Open(); };
        timer.Tick += delegate {
            timer.Stop();
            if (!connected) {
                Text = "Phone Work · 检查私网连接";
                retry.Visible = true;
            }
        };
        FormClosed += delegate { timer.Dispose(); };
        Shown += Init;
    }

    async void Init(object sender, EventArgs args)
    {
        try {
            var address = File.ReadAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"station.txt")).Trim();
            if (!Uri.TryCreate(address,UriKind.Absolute,out station) || station.UserInfo != "" ||
                station.AbsolutePath != "/" || station.Query != "" || station.Fragment != "" ||
                !(station.Scheme == "https" || (station.Scheme == "http" && station.IsLoopback)) ||
                !System.Text.RegularExpressions.Regex.IsMatch(station.Host, @"^[a-zA-Z0-9.-]+$"))
                throw new InvalidDataException();
            using (var reader = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("static.sha256"))) {
                string line;
                while ((line = reader.ReadLine()) != null)
                    hashes.Add(line.Substring(68),line.Substring(0,64));
            }
            var data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "PhoneWork", "WebViewProfile");
            var env = await CoreWebView2Environment.CreateAsync(null, data, new CoreWebView2EnvironmentOptions("--no-proxy-server"));
            await view.EnsureCoreWebView2Async(env);
            var web = view.CoreWebView2;
            // WebView2 applies the Windows display scale before Zivora checks the CSS viewport.
            double ratio = double.Parse(await web.ExecuteScriptAsync("window.devicePixelRatio"),
                System.Globalization.CultureInfo.InvariantCulture) / view.ZoomFactor;
            Action fit = delegate {
                double factor = Math.Min(1.6, Math.Min(view.Width / 1160.0, view.Height / 680.0));
                view.ZoomFactor = Math.Min(1, Math.Max(0.75, factor) / ratio);
                scale = ratio * view.ZoomFactor;
                LayoutDock();
            };
            fit();
            view.Resize += delegate { if (view.Width > 0 && view.Height > 0) fit(); };
            web.Settings.IsZoomControlEnabled = false;
            web.Settings.AreDevToolsEnabled = false;
            web.Settings.AreHostObjectsAllowed = false;
            web.Settings.IsNonClientRegionSupportEnabled = true;
            web.Settings.IsWebMessageEnabled = true;
            web.WebMessageReceived += (s,e) => {
                var source = new Uri(e.Source);
                if (!Trusted(source) || !source.AbsolutePath.StartsWith("/grok/",StringComparison.Ordinal)) return;
                string message;
                try { message=e.TryGetWebMessageAsString(); } catch { return; }
                if (message.StartsWith("link:",StringComparison.Ordinal)) { External(message.Substring(5)); return; }
                if (message=="close-link") { CloseDock(); return; }
                switch (e.WebMessageAsJson) {
                    case "\"min\"": WindowState = FormWindowState.Minimized; break;
                    case "\"zoom\"": WindowState = WindowState == FormWindowState.Maximized
                        ? FormWindowState.Normal : FormWindowState.Maximized; break;
                    case "\"close\"": BeginInvoke(new Action(Close)); break;
                }
            };
            using (var script = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("window.js")))
                await web.AddScriptToExecuteOnDocumentCreatedAsync(script.ReadToEnd().Replace("__STATION__",station.GetLeftPart(UriPartial.Authority)));
            web.Settings.IsStatusBarEnabled = false;
            web.Settings.AreBrowserAcceleratorKeysEnabled = false;
            web.NewWindowRequested += (s,e) => { e.Handled = true; if(e.IsUserInitiated) External(e.Uri); };
            web.PermissionRequested += (s,e) => { e.State = CoreWebView2PermissionState.Deny; };
            web.NavigationStarting += (s,e) => {
                Uri uri;
                e.Cancel = !Uri.TryCreate(e.Uri, UriKind.Absolute, out uri) || !Trusted(uri)
                    || !uri.AbsolutePath.StartsWith("/grok/",StringComparison.Ordinal);
                if (e.Cancel && e.IsUserInitiated && !e.IsRedirected) External(e.Uri);
            };
            web.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All,
                CoreWebView2WebResourceRequestSourceKinds.All);
            web.WebResourceRequested += Serve;
            web.NavigationCompleted += (s,e) => {
                status.Visible = !e.IsSuccess;
                if (!e.IsSuccess) Fail("页面未能打开，请检查本地资源和私网连接。");
            };
            web.WebResourceResponseReceived += (s,e) => {
                var url = new Uri(e.Request.Uri);
                if (!Trusted(url) || url.AbsolutePath != "/zivora-api/me") return;
                if (e.Response.StatusCode == 200 || e.Response.StatusCode == 401) {
                    connected = true;
                    status.Visible = false;
                    timer.Stop();
                    retry.Visible = false;
                    Text = e.Response.StatusCode == 200 ? "Phone Work" : "Phone Work · 等待配对";
                }
            };
            Open();
        } catch {
            if (!IsDisposed) status.Text = "启动失败，请检查 WebView2 运行时和本地安装文件。";
        }
    }

    Panel dock;
    WebView2 browser;
    Label addressBar;
    Uri pendingLink;
    double scale = 1;

    bool PublicLink(string address, out Uri link)
    {
        return Uri.TryCreate(address, UriKind.Absolute, out link) &&
            (link.Scheme == "https" || link.Scheme == "http") && link.UserInfo == "" &&
            !link.IsLoopback && !String.Equals(link.IdnHost.TrimEnd('.'),station.IdnHost.TrimEnd('.'),StringComparison.OrdinalIgnoreCase);
    }

    void LayoutDock()
    {
        if (dock == null || ClientSize.Width < 1) return;
        int top = (int)Math.Ceiling(52*scale);
        int width = Math.Max(1, (int)Math.Round(Math.Min(ClientSize.Width*.46,ClientSize.Width-460*scale)));
        dock.SetBounds(ClientSize.Width-width,top,width,Math.Max(1,ClientSize.Height-top));
        browser.ZoomFactor = Math.Max(.65,Math.Min(1,scale));
    }

    void CloseDock()
    {
        if (dock == null) return;
        var old = dock;
        dock = null;
        browser = null;
        old.Dispose();
        view.CoreWebView2.PostWebMessageAsString("link-closed");
        view.Focus();
    }

    Button Tool(string label,int width,Action click)
    {
        var b = new Button {Text=label,Width=width,Dock=DockStyle.Right,FlatStyle=FlatStyle.Flat,
            ForeColor=Color.White,BackColor=Color.FromArgb(32,32,32),Cursor=Cursors.Hand};
        b.FlatAppearance.BorderSize=0;
        b.Click += delegate { click(); };
        return b;
    }

    async void External(string address)
    {
        Uri link;
        if (!PublicLink(address,out link)) return;
        pendingLink = link;
        view.CoreWebView2.PostWebMessageAsString("link-open");
        if (dock != null) {
            if (browser.CoreWebView2 != null) browser.CoreWebView2.Navigate(address);
            return;
        }
        var pane = dock = new Panel {BackColor=Color.FromArgb(52,52,52),Padding=new Padding(1,0,0,0)};
        var child = browser = new WebView2 {Dock=DockStyle.Fill};
        var bar = new Panel {Dock=DockStyle.Top,Height=44,BackColor=Color.FromArgb(32,32,32)};
        addressBar = new Label {Text="正在加载 · "+link.IdnHost,AutoEllipsis=true,ForeColor=Color.White,
            TextAlign=ContentAlignment.MiddleLeft,Dock=DockStyle.Fill};
        bar.Controls.Add(addressBar);
        bar.Controls.Add(Tool("关闭",54,CloseDock));
        bar.Controls.Add(Tool("浏览器打开",94,delegate {
            Uri target;
            if (PublicLink(child.Source == null ? pendingLink.AbsoluteUri : child.Source.AbsoluteUri,out target))
                OpenBrowser(target.AbsoluteUri);
        }));
        bar.Controls.Add(Tool("刷新",52,delegate { if(child.CoreWebView2!=null) child.Reload(); }));
        var back=Tool("返回",52,delegate { if(child.CanGoBack) child.GoBack(); });
        back.Dock=DockStyle.Left;
        back.Enabled=false;
        bar.Controls.Add(back);
        pane.Controls.Add(child);
        pane.Controls.Add(bar);
        Controls.Add(pane);
        pane.BringToFront();
        LayoutDock();
        try {
            // Separate user data, no workstation cookies, injected scripts or host bridge.
            var folder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"PhoneWork","LinkProfile");
            var env=await CoreWebView2Environment.CreateAsync(null,folder);
            if (dock!=pane) return;
            await child.EnsureCoreWebView2Async(env);
            if (dock!=pane) return;
            var web=child.CoreWebView2;
            web.Settings.IsWebMessageEnabled=false;
            web.Settings.AreHostObjectsAllowed=false;
            web.Settings.AreDevToolsEnabled=false;
            web.Settings.IsPasswordAutosaveEnabled=false;
            web.Settings.IsGeneralAutofillEnabled=false;
            web.PermissionRequested+=(s,e)=>e.State=CoreWebView2PermissionState.Deny;
            web.DownloadStarting+=(s,e)=>e.Cancel=true;
            web.LaunchingExternalUriScheme+=(s,e)=>e.Cancel=true;
            web.NavigationStarting+=(s,e)=>{
                Uri target;
                e.Cancel=!PublicLink(e.Uri,out target);
                if(dock==pane) addressBar.Text=e.Cancel?"已阻止跳转":"正在加载 · "+target.IdnHost;
            };
            web.NewWindowRequested+=(s,e)=>{
                e.Handled=true;
                Uri target;
                if(e.IsUserInitiated && PublicLink(e.Uri,out target))
                    BeginInvoke(new Action(delegate {if(dock==pane) web.Navigate(target.AbsoluteUri);}));
            };
            web.HistoryChanged+=delegate {if(dock==pane) back.Enabled=child.CanGoBack;};
            web.DOMContentLoaded+=delegate {
                if(dock==pane && child.Source!=null)
                    addressBar.Text=child.Source.GetLeftPart(UriPartial.Authority);
            };
            web.NavigationCompleted+=(s,e)=>{
                if(dock!=pane || child.Source==null) return;
                addressBar.Text=(e.IsSuccess?"":"加载失败 · ")+child.Source.GetLeftPart(UriPartial.Authority);
            };
            LayoutDock();
            web.Navigate(pendingLink.AbsoluteUri);
        } catch {
            if(dock==pane) addressBar.Text="加载失败，请关闭重试";
        }
    }

    void OpenBrowser(string address)
    {
        Uri link;
        if (!Uri.TryCreate(address,UriKind.Absolute,out link) || link.Host == station.Host ||
            link.UserInfo != "" || (link.Scheme != "https" && link.Scheme != "http")) return;
        BeginInvoke(new Action(delegate {
            if (MessageBox.Show(this,link.GetLeftPart(UriPartial.Authority),"\u5728\u9ed8\u8ba4\u6d4f\u89c8\u5668\u6253\u5f00\u5916\u90e8\u94fe\u63a5\uff1f",
                MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            try { System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(link.AbsoluteUri){UseShellExecute=true}); }
            catch (System.ComponentModel.Win32Exception) { MessageBox.Show(this,"\u65e0\u6cd5\u6253\u5f00\u9ed8\u8ba4\u6d4f\u89c8\u5668"); }
        }));
    }

    bool Trusted(Uri uri)
    {
        return uri.Scheme == station.Scheme && uri.Authority == station.Authority && uri.UserInfo == "";
    }
    void Open()
    {
        connected = false;
        Text = "Phone Work · 连接中";
        retry.Visible = false;
        timer.Stop();
        timer.Start();
        view.CoreWebView2.Navigate(Home);
    }
    void Fail(string message)
    {
        timer.Stop();
        status.Text = message;
        status.Visible = retry.Visible = true;
    }
    static string Mime(string file)
    {
        switch (Path.GetExtension(file)) {
            case ".js": case ".mjs": return "text/javascript";
            case ".html": return "text/html; charset=utf-8";
            case ".css": return "text/css";
            case ".png": return "image/png";
            case ".svg": return "image/svg+xml";
            case ".jpg": return "image/jpeg";
            case ".webp": return "image/webp";
            case ".woff2": return "font/woff2";
            case ".wav": return "audio/wav";
            case ".mp3": return "audio/mpeg";
            default: return "application/octet-stream";
        }
    }
    void Serve(object sender, CoreWebView2WebResourceRequestedEventArgs e)
    {
        var uri = new Uri(e.Request.Uri);
        if (uri.Scheme == "blob" || uri.Scheme == "data") return;
        string path = uri.AbsolutePath;
        bool api = path.StartsWith("/zivora-api/",StringComparison.Ordinal);
        if (api && (Trusted(uri) || (uri.Scheme == (station.Scheme=="https"?"wss":"ws") && uri.Authority == station.Authority && uri.UserInfo == ""))) return;
        var env = view.CoreWebView2.Environment;
        if (Trusted(uri) && path.StartsWith("/grok/",StringComparison.Ordinal) && e.Request.Method == "GET") {
            string key = path == "/grok/" ? "index.html" : Uri.UnescapeDataString(path.Substring(6));
            string expected;
            if (hashes.TryGetValue(key,out expected)) {
                try {
                    var bytes = File.ReadAllBytes(Path.Combine(root,key));
                    using (var sha = SHA256.Create()) {
                        if (!String.Equals(BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-",""),
                            expected,StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException();
                    }
                    if (key == "index.html") {
                        var utf = System.Text.Encoding.UTF8;
                        bytes = utf.GetBytes(System.Text.RegularExpressions.Regex.Replace(utf.GetString(bytes),
                            @"wss://[a-zA-Z0-9.:-]+", (station.Scheme=="https"?"wss://":"ws://")+station.Authority));
                    }
                    e.Response = env.CreateWebResourceResponse(new MemoryStream(bytes,false),200,"OK",
                        "Content-Type: " + Mime(key) + "\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff");
                    return;
                } catch (IOException) { Fail("本地页面文件缺失或校验失败，请重新安装。"); }
                catch (UnauthorizedAccessException) { Fail("无法读取本地页面文件。"); }
                catch (InvalidDataException) { Fail("本地页面校验失败，请重新安装。"); }
            }
        }
        e.Response = env.CreateWebResourceResponse(null,404,"Not Found","Cache-Control: no-store");
    }
}

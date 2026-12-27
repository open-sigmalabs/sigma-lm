// Installateur leger de Sigma (Windows, .NET Framework 4.x, sans Python).
// Il telecharge Sigma.exe depuis la derniere release GitHub, l'installe pour
// l'utilisateur dans %LOCALAPPDATA%\Programs\Sigma, cree les raccourcis et
// ouvre Sigma. La croix annule et nettoie ; le bouton reduire continue.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Threading;
using System.Windows.Forms;

internal static class Program
{
    internal const string DefaultUrl = "https://github.com/open-sigmalabs/sigma-lm/releases/latest/download/Sigma.exe";
    internal const string DefaultChecksumUrl = "https://github.com/open-sigmalabs/sigma-lm/releases/latest/download/SHA256SUMS";

    [DllImport("user32.dll")]
    private static extern bool SetProcessDPIAware();

    internal static string Env(string name, string fallback)
    {
        string value = Environment.GetEnvironmentVariable(name);
        return string.IsNullOrEmpty(value) ? fallback : value;
    }

    [STAThread]
    private static void Main()
    {
        SetProcessDPIAware();
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
        string url = Env("SIGMA_SETUP_URL", DefaultUrl);
        string expectedHash = Env("SIGMA_SETUP_SHA256", "").Trim();
        string checksumUrl = Env("SIGMA_SETUP_SHA256_URL", "");
        bool allowNoHash = Env("SIGMA_SETUP_ALLOW_NO_HASH", "") == "1";
        if (checksumUrl.Length == 0 && expectedHash.Length == 0 &&
            string.Equals(url, DefaultUrl, StringComparison.OrdinalIgnoreCase))
        {
            checksumUrl = DefaultChecksumUrl;
        }
        string defaultDir = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "Programs", "Sigma");
        string dir = Env("SIGMA_SETUP_DIR", defaultDir);
        bool noLaunch = Env("SIGMA_SETUP_NO_LAUNCH", "") == "1";
        bool noShortcuts = Env("SIGMA_SETUP_NO_SHORTCUTS", "") == "1";
        Application.Run(new InstallerContext(
            url, dir, noLaunch, noShortcuts, expectedHash, checksumUrl, allowNoHash));
    }

    internal static Image LoadLogo()
    {
        try
        {
            using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("SigmaSetup.logo.png"))
            {
                if (stream == null) return null;
                using (Image image = Image.FromStream(stream)) return new Bitmap(image);
            }
        }
        catch (Exception)
        {
            return null;
        }
    }

    internal static Icon LoadIcon()
    {
        try { return Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
        catch (Exception) { return null; }
    }

    internal static GraphicsPath RoundRect(RectangleF rect, float radius)
    {
        float diameter = radius * 2f;
        if (diameter > rect.Width) diameter = rect.Width;
        if (diameter > rect.Height) diameter = rect.Height;
        GraphicsPath path = new GraphicsPath();
        path.AddArc(rect.X, rect.Y, diameter, diameter, 180f, 90f);
        path.AddArc(rect.Right - diameter, rect.Y, diameter, diameter, 270f, 90f);
        path.AddArc(rect.Right - diameter, rect.Bottom - diameter, diameter, diameter, 0f, 90f);
        path.AddArc(rect.X, rect.Bottom - diameter, diameter, diameter, 90f, 90f);
        path.CloseFigure();
        return path;
    }
}

internal sealed class InstallerContext : ApplicationContext
{
    private readonly string _url;
    private readonly string _dir;
    private readonly bool _noLaunch;
    private readonly bool _noShortcuts;
    private readonly string _expectedHash;
    private readonly string _checksumUrl;
    private readonly bool _allowNoHash;
    private SplashForm _splash;
    private System.Windows.Forms.Timer _timer;

    public InstallerContext(
        string url, string dir, bool noLaunch, bool noShortcuts,
        string expectedHash, string checksumUrl, bool allowNoHash)
    {
        _url = url;
        _dir = dir;
        _noLaunch = noLaunch;
        _noShortcuts = noShortcuts;
        _expectedHash = expectedHash;
        _checksumUrl = checksumUrl;
        _allowNoHash = allowNoHash;
        _splash = new SplashForm();
        _splash.Show();
        _timer = new System.Windows.Forms.Timer();
        _timer.Interval = 1000;
        _timer.Tick += OnTick;
        _timer.Start();
    }

    private void OnTick(object sender, EventArgs e)
    {
        _timer.Stop();
        _timer.Dispose();
        _timer = null;
        MainForm main = new MainForm(
            _url, _dir, _noLaunch, _noShortcuts, _expectedHash, _checksumUrl, _allowNoHash);
        main.FormClosed += delegate { ExitThread(); };
        main.Show();
        main.Activate();
        if (_splash != null)
        {
            _splash.Close();
            _splash.Dispose();
            _splash = null;
        }
        main.StartDownload();
    }
}

internal sealed class SplashForm : Form
{
    private readonly Image _logo;

    public SplashForm()
    {
        _logo = Program.LoadLogo();
        FormBorderStyle = FormBorderStyle.None;
        ShowInTaskbar = false;
        TopMost = true;
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(112, 112);
        BackColor = Color.White;
        Text = "Sigma";
        Icon = Program.LoadIcon();
        DoubleBuffered = true;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint |
                 ControlStyles.OptimizedDoubleBuffer, true);
        using (GraphicsPath path = Program.RoundRect(new RectangleF(0f, 0f, 112f, 112f), 20f))
        {
            Region = new Region(path);
        }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
        e.Graphics.InterpolationMode = InterpolationMode.HighQualityBicubic;
        if (_logo != null)
        {
            e.Graphics.DrawImage(_logo, new Rectangle(20, 20, 72, 72));
        }
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing && _logo != null) _logo.Dispose();
        base.Dispose(disposing);
    }
}

internal sealed class MainForm : Form
{
    private const int LogicalWidth = 720;
    private const int LogicalHeight = 390;
    private const float BtnSize = 30f;

    private readonly string _url;
    private readonly string _installDir;
    private readonly string _targetExe;
    private readonly bool _noLaunch;
    private readonly bool _noShortcuts;
    private readonly string _expectedHash;
    private readonly string _checksumUrl;
    private readonly bool _allowNoHash;
    private readonly Image _logo;
    private readonly RectangleF _btnMin = new RectangleF(624f, 18f, BtnSize, BtnSize);
    private readonly RectangleF _btnClose = new RectangleF(668f, 18f, BtnSize, BtnSize);

    private float _scale = 1f;
    private int _progress;
    private string _error = "";
    private bool _hoverMin;
    private bool _hoverClose;

    private volatile bool _cancel;
    private volatile bool _finished;
    private volatile bool _createdDir;
    private volatile bool _exeExisted;
    private volatile bool _installed;

    private Thread _worker;
    private string _tempDir;
    private string _tempFile;

    private readonly object _netLock = new object();
    private HttpWebRequest _request;
    private HttpWebResponse _response;
    private Stream _remote;

    public MainForm(
        string url, string dir, bool noLaunch, bool noShortcuts,
        string expectedHash, string checksumUrl, bool allowNoHash)
    {
        _url = url;
        _installDir = dir;
        _targetExe = Path.Combine(dir, "Sigma.exe");
        _noLaunch = noLaunch;
        _noShortcuts = noShortcuts;
        _expectedHash = expectedHash;
        _checksumUrl = checksumUrl;
        _allowNoHash = allowNoHash;
        _logo = Program.LoadLogo();

        FormBorderStyle = FormBorderStyle.None;
        StartPosition = FormStartPosition.CenterScreen;
        Text = "Sigma — Installation";
        BackColor = Color.FromArgb(22, 22, 24);
        ClientSize = new Size(LogicalWidth, LogicalHeight);
        Icon = Program.LoadIcon();
        DoubleBuffered = true;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint |
                 ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);

        MouseMove += OnMouseMove;
        MouseLeave += OnMouseLeave;
        MouseClick += OnMouseClick;
    }

    protected override void OnLoad(EventArgs e)
    {
        base.OnLoad(e);
        using (Graphics graphics = CreateGraphics())
        {
            _scale = graphics.DpiX / 96f;
        }
        if (_scale < 1f) _scale = 1f;
        ClientSize = new Size(
            (int)Math.Round(LogicalWidth * _scale),
            (int)Math.Round(LogicalHeight * _scale));
        using (GraphicsPath path = Program.RoundRect(
            new RectangleF(0f, 0f, ClientSize.Width, ClientSize.Height), 24f * _scale))
        {
            Region = new Region(path);
        }
        Rectangle area = Screen.PrimaryScreen.WorkingArea;
        Location = new Point(
            area.X + (area.Width - Width) / 2,
            area.Y + (area.Height - Height) / 2);
    }

    private PointF ToLogical(MouseEventArgs e)
    {
        return new PointF(e.X / _scale, e.Y / _scale);
    }

    private void OnMouseMove(object sender, MouseEventArgs e)
    {
        PointF p = ToLogical(e);
        bool hoverMin = _btnMin.Contains(p);
        bool hoverClose = _btnClose.Contains(p);
        if (hoverMin != _hoverMin || hoverClose != _hoverClose)
        {
            _hoverMin = hoverMin;
            _hoverClose = hoverClose;
            Invalidate();
        }
        Cursor = (hoverMin || hoverClose) ? Cursors.Hand : Cursors.Default;
    }

    private void OnMouseLeave(object sender, EventArgs e)
    {
        if (_hoverMin || _hoverClose)
        {
            _hoverMin = false;
            _hoverClose = false;
            Invalidate();
        }
        Cursor = Cursors.Default;
    }

    private void OnMouseClick(object sender, MouseEventArgs e)
    {
        if (e.Button != MouseButtons.Left) return;
        PointF p = ToLogical(e);
        if (_btnClose.Contains(p))
        {
            Close();
            return;
        }
        if (_btnMin.Contains(p))
        {
            WindowState = FormWindowState.Minimized;
        }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        Graphics g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.InterpolationMode = InterpolationMode.HighQualityBicubic;
        g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
        g.ScaleTransform(_scale, _scale);
        g.Clear(Color.FromArgb(22, 22, 24));

        // Fond avec un léger dégradé
        using (LinearGradientBrush brush = new LinearGradientBrush(
            new RectangleF(0, 0, LogicalWidth, LogicalHeight),
            Color.FromArgb(28, 28, 30),
            Color.FromArgb(22, 22, 24),
            90f))
        {
            g.FillRectangle(brush, new RectangleF(0, 0, LogicalWidth, LogicalHeight));
        }

        using (GraphicsPath border = Program.RoundRect(
            new RectangleF(0.5f, 0.5f, LogicalWidth - 1f, LogicalHeight - 1f), 24f))
        using (Pen borderPen = new Pen(Color.FromArgb(42, 42, 46), 1.5f))
        {
            g.DrawPath(borderPen, border);
        }

        DrawControl(g, _btnMin, _hoverMin, false);
        DrawControl(g, _btnClose, _hoverClose, true);

        string title;
        if (_error.Length > 0) title = "Oups ! Une erreur est survenue";
        else if (_progress >= 100) title = "Sigma est prêt !";
        else title = "Installation de Sigma";

        using (Font titleFont = new Font("Segoe UI Semibold", 28f, FontStyle.Regular, GraphicsUnit.Pixel))
        using (SolidBrush titleBrush = new SolidBrush(Color.White))
        using (StringFormat titleFormat = new StringFormat())
        {
            titleFormat.Alignment = StringAlignment.Center;
            titleFormat.LineAlignment = StringAlignment.Center;
            g.DrawString(title, titleFont, titleBrush, new RectangleF(56f, 82f, 608f, 40f), titleFormat);
        }

        if (_error.Length > 0)
        {
            using (Font errorFont = new Font("Segoe UI", 13f, FontStyle.Regular, GraphicsUnit.Pixel))
            using (SolidBrush errorBrush = new SolidBrush(Color.FromArgb(242, 139, 130)))
            using (StringFormat errorFormat = new StringFormat())
            {
                errorFormat.Alignment = StringAlignment.Center;
                errorFormat.LineAlignment = StringAlignment.Center;
                errorFormat.Trimming = StringTrimming.EllipsisCharacter;
                g.DrawString(_error, errorFont, errorBrush, new RectangleF(56f, 122f, 608f, 40f), errorFormat);
            }
        }
        else
        {
            string detail = _progress >= 100 ? "Lancement imminent..." : $"Téléchargement des composants ({_progress}%)";
            using (Font detailFont = new Font("Segoe UI", 14f, FontStyle.Regular, GraphicsUnit.Pixel))
            using (SolidBrush detailBrush = new SolidBrush(Color.FromArgb(154, 160, 166)))
            using (StringFormat detailFormat = new StringFormat())
            {
                detailFormat.Alignment = StringAlignment.Center;
                detailFormat.LineAlignment = StringAlignment.Center;
                g.DrawString(detail, detailFont, detailBrush, new RectangleF(56f, 122f, 608f, 20f), detailFormat);
            }
        }

        // Barre de progression moderne
        float trackY = 170f;
        using (GraphicsPath trackPath = Program.RoundRect(new RectangleF(100f, trackY, 520f, 6f), 3f))
        using (SolidBrush trackBrush = new SolidBrush(Color.FromArgb(48, 48, 52)))
        {
            g.FillPath(trackBrush, trackPath);
        }

        if (_progress > 0)
        {
            float width = 520f * Math.Max(0, Math.Min(100, _progress)) / 100f;
            if (width < 6f) width = 6f;
            using (GraphicsPath fillPath = Program.RoundRect(new RectangleF(100f, trackY, width, 6f), 3f))
            using (LinearGradientBrush fillBrush = new LinearGradientBrush(
                new RectangleF(100f, trackY, width, 6f),
                Color.FromArgb(168, 199, 250),
                Color.FromArgb(120, 170, 245),
                0f))
            {
                g.FillPath(fillBrush, fillPath);
            }
        }

        if (_logo != null)
        {
            // Logo plus grand et centré avec une ombre légère
            float logoSize = 96f;
            float logoX = (LogicalWidth - logoSize) / 2f;
            float logoY = 230f;
            
            // Halo derrière le logo
            using (GraphicsPath haloPath = new GraphicsPath())
            {
                haloPath.AddEllipse(logoX - 20f, logoY - 20f, logoSize + 40f, logoSize + 40f);
                using (PathGradientBrush halo = new PathGradientBrush(haloPath))
                {
                    halo.CenterColor = Color.FromArgb(15, 168, 199, 250);
                    halo.SurroundColors = new Color[] { Color.Transparent };
                    g.FillPath(halo, haloPath);
                }
            }
            
            g.DrawImage(_logo, new RectangleF(logoX, logoY, logoSize, logoSize));
        }
    }

    private void DrawControl(Graphics g, RectangleF rect, bool hover, bool close)
    {
        if (hover)
        {
            Color background = close
                ? Color.FromArgb(64, 234, 67, 53)
                : Color.FromArgb(20, 255, 255, 255);
            using (GraphicsPath path = Program.RoundRect(rect, 8f))
            using (SolidBrush brush = new SolidBrush(background))
            {
                g.FillPath(brush, path);
            }
        }
        Color ink = (hover && close)
            ? Color.FromArgb(242, 139, 130)
            : Color.FromArgb(168, 199, 250);
        using (Pen pen = new Pen(ink, 2f))
        {
            pen.StartCap = LineCap.Round;
            pen.EndCap = LineCap.Round;
            if (close)
            {
                g.DrawLine(pen, rect.X + 9f, rect.Y + 9f, rect.X + 21f, rect.Y + 21f);
                g.DrawLine(pen, rect.X + 21f, rect.Y + 9f, rect.X + 9f, rect.Y + 21f);
            }
            else
            {
                g.DrawLine(pen, rect.X + 8f, rect.Y + 15f, rect.X + 22f, rect.Y + 15f);
            }
        }
    }

    public void StartDownload()
    {
        _tempDir = Path.Combine(Path.GetTempPath(), "sigma-install-" + Guid.NewGuid().ToString("N"));
        try
        {
            Directory.CreateDirectory(_tempDir);
        }
        catch (Exception ex)
        {
            ShowError(Describe(ex));
            return;
        }
        _tempFile = Path.Combine(_tempDir, "Sigma.exe");
        _worker = new Thread(RunWorker);
        _worker.IsBackground = true;
        _worker.Name = "sigma-telechargement";
        _worker.SetApartmentState(ApartmentState.STA);
        _worker.Start();
    }

    private void Post(Action action)
    {
        if (IsDisposed) return;
        try
        {
            if (IsHandleCreated) BeginInvoke(action);
        }
        catch (Exception)
        {
        }
    }

    private void RunWorker()
    {
        try
        {
            Download();
            if (_cancel) return;
            Post(delegate { _progress = 100; Invalidate(); });
            Thread.Sleep(450);
            if (_cancel) return;
            InstallAndLaunch();
            if (_cancel) return;
            _finished = true;
            CleanupTemp();
            Post(delegate { Close(); });
        }
        catch (Exception ex)
        {
            if (_cancel) return;
            string message = Describe(ex);
            Post(delegate { ShowError(message); });
        }
    }

    private void ShowError(string message)
    {
        _error = message;
        Invalidate();
    }

    private void Download()
    {
        HttpWebRequest request = (HttpWebRequest)WebRequest.Create(_url);
        request.UserAgent = "Sigma-Installer";
        request.Timeout = 30000;
        request.ReadWriteTimeout = 30000;
        request.AllowAutoRedirect = true;
        lock (_netLock)
        {
            if (_cancel)
            {
                request.Abort();
                return;
            }
            _request = request;
        }
        HttpWebResponse response = (HttpWebResponse)request.GetResponse();
        lock (_netLock)
        {
            _response = response;
        }
        try
        {
            long total = response.ContentLength;
            long received = 0;
            int last = -1;
            using (Stream remote = response.GetResponseStream())
            {
                lock (_netLock)
                {
                    _remote = remote;
                }
                using (FileStream local = File.Create(_tempFile))
                {
                    byte[] buffer = new byte[256 * 1024];
                    while (true)
                    {
                        if (_cancel) return;
                        int count = remote.Read(buffer, 0, buffer.Length);
                        if (count <= 0) break;
                        local.Write(buffer, 0, count);
                        received += count;
                        if (total > 0)
                        {
                            int percent = (int)(received * 100 / total);
                            if (percent > 99) percent = 99;
                            if (percent != last)
                            {
                                last = percent;
                                int value = percent;
                                Post(delegate { _progress = value; Invalidate(); });
                            }
                        }
                    }
                }
                lock (_netLock)
                {
                    _remote = null;
                }
            }
            if (_cancel) return;
            if (received <= 0) throw new IOException("Le fichier téléchargé est vide.");
            byte[] header = new byte[2];
            using (FileStream check = File.OpenRead(_tempFile))
            {
                if (check.Read(header, 0, 2) != 2 || header[0] != (byte)'M' || header[1] != (byte)'Z')
                {
                    throw new IOException("Le fichier téléchargé n'est pas un exécutable Windows.");
                }
            }
            VerifyHash();
        }
        finally
        {
            lock (_netLock)
            {
                _remote = null;
                _response = null;
                _request = null;
            }
            try { response.Close(); }
            catch (Exception)
            {
            }
        }
    }

    private static bool IsHex(string text)
    {
        if (text == null || text.Length != 64) return false;
        foreach (char c in text)
        {
            bool ok = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
            if (!ok) return false;
        }
        return true;
    }

    private static string ComputeSha256(string path)
    {
        using (SHA256 sha = SHA256.Create())
        using (FileStream stream = File.OpenRead(path))
        {
            return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
        }
    }

    private string FetchExpectedHash()
    {
        string expected = _expectedHash.Trim().ToLowerInvariant();
        if (expected.Length > 0) return expected;
        if (_checksumUrl.Length == 0) return "";
        HttpWebRequest request = (HttpWebRequest)WebRequest.Create(_checksumUrl);
        request.UserAgent = "Sigma-Installer";
        request.Timeout = 20000;
        request.ReadWriteTimeout = 20000;
        request.AllowAutoRedirect = true;
        using (HttpWebResponse response = (HttpWebResponse)request.GetResponse())
        using (StreamReader reader = new StreamReader(response.GetResponseStream()))
        {
            string text = reader.ReadToEnd();
            foreach (string raw in text.Split(new char[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries))
            {
                string line = raw.Trim();
                if (line.Length == 0) continue;
                int split = line.IndexOfAny(new char[] { ' ', '\t', '*' });
                string hash = split > 0 ? line.Substring(0, split) : line;
                string fileName = split > 0 ? line.Substring(split + 1).Trim().TrimStart('*') : "";
                if (!IsHex(hash)) continue;
                if (fileName.Length == 0 || fileName.EndsWith("Sigma.exe", StringComparison.OrdinalIgnoreCase))
                {
                    return hash.ToLowerInvariant();
                }
            }
        }
        return "";
    }

    private void VerifyHash()
    {
        string expected = _expectedHash.Trim().ToLowerInvariant();
        if (expected.Length == 0 && _checksumUrl.Length > 0)
        {
            try
            {
                expected = FetchExpectedHash();
            }
            catch (Exception ex)
            {
                throw new IOException("Impossible de lire SHA256SUMS : " + Describe(ex));
            }
        }
        if (expected.Length == 0)
        {
            if (_checksumUrl.Length == 0 || _allowNoHash) return;
            throw new IOException("Empreinte SHA-256 introuvable pour Sigma.exe.");
        }
        if (!IsHex(expected))
        {
            throw new IOException("Empreinte SHA-256 invalide.");
        }
        string actual = ComputeSha256(_tempFile);
        if (!string.Equals(actual, expected, StringComparison.OrdinalIgnoreCase))
        {
            throw new IOException("Le fichier téléchargé ne correspond pas à l'empreinte SHA-256 attendue.");
        }
    }

    private void InstallAndLaunch()
    {
        bool dirExisted = Directory.Exists(_installDir);
        Directory.CreateDirectory(_installDir);
        if (!dirExisted) _createdDir = true;
        _exeExisted = File.Exists(_targetExe);
        string part = _targetExe + ".part";
        try
        {
            using (FileStream source = File.OpenRead(_tempFile))
            using (FileStream destination = File.Create(part))
            {
                byte[] buffer = new byte[256 * 1024];
                while (true)
                {
                    if (_cancel) return;
                    int count = source.Read(buffer, 0, buffer.Length);
                    if (count <= 0) break;
                    destination.Write(buffer, 0, count);
                }
            }
            if (_cancel) return;
            if (File.Exists(_targetExe)) File.Replace(part, _targetExe, null);
            else File.Move(part, _targetExe);
            _installed = true;
        }
        catch (Exception)
        {
            try
            {
                if (File.Exists(part)) File.Delete(part);
            }
            catch (Exception)
            {
            }
            throw;
        }
        if (_cancel) return;
        if (!_noShortcuts)
        {
            if (InvokeRequired)
            {
                try { Invoke(new Action(CreateShortcuts)); }
                catch (Exception)
                {
                }
            }
            else
            {
                CreateShortcuts();
            }
        }
        if (_cancel) return;
        if (!_noLaunch) LaunchSigma();
    }

    private void CreateShortcuts()
    {
        try
        {
            string desktop = Program.Env(
                "SIGMA_SETUP_DESKTOP_DIR",
                Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory));
            if (!string.IsNullOrEmpty(desktop))
            {
                CreateShortcut(Path.Combine(desktop, "Sigma.lnk"));
            }
        }
        catch (Exception)
        {
        }
        try
        {
            string appData = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
            string defaultStart = string.IsNullOrEmpty(appData)
                ? ""
                : Path.Combine(appData, "Microsoft", "Windows", "Start Menu", "Programs", "Sigma");
            string folder = Program.Env("SIGMA_SETUP_STARTMENU_DIR", defaultStart);
            if (!string.IsNullOrEmpty(folder))
            {
                Directory.CreateDirectory(folder);
                CreateShortcut(Path.Combine(folder, "Sigma.lnk"));
            }
        }
        catch (Exception)
        {
        }
    }

    private void CreateShortcut(string linkPath)
    {
        string folder = Path.GetDirectoryName(linkPath);
        if (!string.IsNullOrEmpty(folder)) Directory.CreateDirectory(folder);
        Type shellType = Type.GetTypeFromProgID("WScript.Shell");
        if (shellType == null) return;
        object shell = Activator.CreateInstance(shellType);
        try
        {
            object shortcut = shellType.InvokeMember(
                "CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { linkPath });
            Type shortcutType = shortcut.GetType();
            shortcutType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, shortcut, new object[] { _targetExe });
            shortcutType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, shortcut, new object[] { _installDir });
            shortcutType.InvokeMember("IconLocation", BindingFlags.SetProperty, null, shortcut, new object[] { _targetExe + ",0" });
            shortcutType.InvokeMember("Description", BindingFlags.SetProperty, null, shortcut, new object[] { "Sigma" });
            shortcutType.InvokeMember("Save", BindingFlags.InvokeMethod, null, shortcut, null);
            Marshal.FinalReleaseComObject(shortcut);
        }
        finally
        {
            Marshal.FinalReleaseComObject(shell);
        }
    }

    private void LaunchSigma()
    {
        ProcessStartInfo info = new ProcessStartInfo();
        info.FileName = _targetExe;
        info.WorkingDirectory = _installDir;
        info.UseShellExecute = false;
        Process.Start(info);
    }

    private void AbortNetwork()
    {
        lock (_netLock)
        {
            try { if (_remote != null) _remote.Close(); }
            catch (Exception)
            {
            }
            try { if (_response != null) _response.Close(); }
            catch (Exception)
            {
            }
            try { if (_request != null) _request.Abort(); }
            catch (Exception)
            {
            }
            _remote = null;
            _response = null;
            _request = null;
        }
    }

    private void CleanupTemp()
    {
        string dir = _tempDir;
        _tempDir = null;
        _tempFile = null;
        if (dir != null)
        {
            try { Directory.Delete(dir, true); }
            catch (Exception)
            {
            }
        }
    }

    private void CleanupOnCancel()
    {
        CleanupTemp();
        try
        {
            string part = _targetExe + ".part";
            if (File.Exists(part)) File.Delete(part);
        }
        catch (Exception)
        {
        }
        if (_installed && _createdDir && !_exeExisted)
        {
            try
            {
                if (File.Exists(_targetExe)) File.Delete(_targetExe);
            }
            catch (Exception)
            {
            }
        }
        if (_createdDir)
        {
            try
            {
                if (Directory.Exists(_installDir) && Directory.GetFileSystemEntries(_installDir).Length == 0)
                {
                    Directory.Delete(_installDir);
                }
            }
            catch (Exception)
            {
            }
        }
    }

    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        if (!_finished)
        {
            _cancel = true;
            AbortNetwork();
            Thread worker = _worker;
            if (worker != null && worker.IsAlive)
            {
                try { worker.Join(2000); }
                catch (Exception)
                {
                }
            }
            CleanupOnCancel();
        }
        else
        {
            CleanupTemp();
        }
        base.OnFormClosing(e);
    }

    private static string Describe(Exception ex)
    {
        WebException web = ex as WebException;
        if (web != null)
        {
            HttpWebResponse response = web.Response as HttpWebResponse;
            if (response != null)
            {
                int code = (int)response.StatusCode;
                if (code == 404) return "Fichier introuvable sur GitHub (HTTP 404).";
                return "Erreur réseau (HTTP " + code + ").";
            }
            if (web.Status == WebExceptionStatus.NameResolutionFailure ||
                web.Status == WebExceptionStatus.ConnectFailure)
            {
                return "Impossible de joindre GitHub. Vérifie la connexion Internet.";
            }
            if (web.Status == WebExceptionStatus.Timeout)
            {
                return "Délai dépassé pendant le téléchargement.";
            }
        }
        if (ex is IOException || ex is UnauthorizedAccessException)
        {
            return ex.Message;
        }
        return string.IsNullOrEmpty(ex.Message) ? "Une erreur est survenue." : ex.Message;
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing && _logo != null) _logo.Dispose();
        base.Dispose(disposing);
    }
}

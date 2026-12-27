// Installateur leger de Sigma (Windows, .NET Framework 4.x, sans Python).
// Il telecharge Sigma.exe depuis la derniere release GitHub, l'installe pour
// l'utilisateur dans %LOCALAPPDATA%\Programs\Sigma, cree les raccourcis et
// ouvre Sigma. La croix annule et nettoie ; le bouton reduire continue ;
// en cas d'echec, « Reessayer » relance le telechargement.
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
        Application.Run(new MainForm(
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

internal sealed class MainForm : Form
{
    private const int LogicalWidth = 520;
    private const int LogicalHeight = 440;
    private const float BtnSize = 32f;

    // memes jetons que le theme sombre de Sigma : un seul accent bleu
    private static readonly Color Fond = Color.FromArgb(19, 19, 20);
    private static readonly Color Surface = Color.FromArgb(40, 42, 45);
    private static readonly Color Contour = Color.FromArgb(53, 55, 59);
    private static readonly Color Texte = Color.FromArgb(227, 227, 227);
    private static readonly Color Doux = Color.FromArgb(154, 160, 166);
    private static readonly Color Accent = Color.FromArgb(66, 133, 244);
    private static readonly Color Vert = Color.FromArgb(129, 201, 149);
    private static readonly Color Rouge = Color.FromArgb(242, 139, 130);

    private static readonly string[] Etapes = { "Téléchargement", "Vérification", "Installation" };

    private readonly string _url;
    private readonly string _installDir;
    private readonly string _targetExe;
    private readonly bool _noLaunch;
    private readonly bool _noShortcuts;
    private readonly string _expectedHash;
    private readonly string _checksumUrl;
    private readonly bool _allowNoHash;
    private readonly Image _logo;
    private readonly RectangleF _btnMin = new RectangleF(436f, 16f, BtnSize, BtnSize);
    private readonly RectangleF _btnClose = new RectangleF(472f, 16f, BtnSize, BtnSize);
    private readonly RectangleF _btnRetry = new RectangleF(180f, 368f, 160f, 40f);

    private readonly System.Windows.Forms.Timer _anim = new System.Windows.Forms.Timer();
    private readonly Stopwatch _clock = Stopwatch.StartNew();

    private float _scale = 1f;
    private int _progress;
    private float _shown;
    private int _stage;
    private long _received;
    private long _total;
    private string _error = "";
    private bool _hoverMin;
    private bool _hoverClose;
    private bool _hoverRetry;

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

    [DllImport("user32.dll")]
    private static extern bool ReleaseCapture();

    [DllImport("user32.dll")]
    private static extern IntPtr SendMessage(IntPtr window, int message, IntPtr wParam, IntPtr lParam);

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
        BackColor = Fond;
        ClientSize = new Size(LogicalWidth, LogicalHeight);
        Icon = Program.LoadIcon();
        DoubleBuffered = true;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint |
                 ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);

        MouseMove += OnMouseMove;
        MouseLeave += OnMouseLeave;
        MouseClick += OnMouseClick;
        MouseDown += OnMouseDown;
        _anim.Interval = 16;
        _anim.Tick += OnAnimate;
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
        _anim.Start();
    }

    protected override void OnShown(EventArgs e)
    {
        base.OnShown(e);
        Activate();
        StartDownload();
    }

    private void OnAnimate(object sender, EventArgs e)
    {
        // la barre rejoint la valeur reelle sans a-coups
        _shown += (_progress - _shown) * 0.18f;
        if (Math.Abs(_progress - _shown) < 0.2f) _shown = _progress;
        if (WindowState != FormWindowState.Minimized) Invalidate();
    }

    private PointF ToLogical(MouseEventArgs e)
    {
        return new PointF(e.X / _scale, e.Y / _scale);
    }

    private bool OnRetry(PointF p)
    {
        return _error.Length > 0 && _btnRetry.Contains(p);
    }

    private void OnMouseMove(object sender, MouseEventArgs e)
    {
        PointF p = ToLogical(e);
        _hoverMin = _btnMin.Contains(p);
        _hoverClose = _btnClose.Contains(p);
        _hoverRetry = OnRetry(p);
        Cursor = (_hoverMin || _hoverClose || _hoverRetry) ? Cursors.Hand : Cursors.Default;
        Invalidate();
    }

    private void OnMouseLeave(object sender, EventArgs e)
    {
        _hoverMin = false;
        _hoverClose = false;
        _hoverRetry = false;
        Cursor = Cursors.Default;
        Invalidate();
    }

    private void OnMouseDown(object sender, MouseEventArgs e)
    {
        PointF p = ToLogical(e);
        if (e.Button != MouseButtons.Left || _btnMin.Contains(p) || _btnClose.Contains(p) || OnRetry(p)) return;
        // fenetre sans bordure : on la deplace en la saisissant n'importe ou
        ReleaseCapture();
        SendMessage(Handle, 0xA1, (IntPtr)2, IntPtr.Zero);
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
            return;
        }
        if (OnRetry(p)) Retry();
    }

    private void Retry()
    {
        if (_worker != null && _worker.IsAlive) return;
        CleanupTemp();
        _error = "";
        _progress = 0;
        _shown = 0f;
        _stage = 0;
        _received = 0;
        _total = 0;
        StartDownload();
    }

    protected override void OnKeyDown(KeyEventArgs e)
    {
        base.OnKeyDown(e);
        if (e.KeyCode == Keys.Escape) Close();
        else if (e.KeyCode == Keys.Enter && _error.Length > 0) Retry();
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        Graphics g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.InterpolationMode = InterpolationMode.HighQualityBicubic;
        g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
        g.ScaleTransform(_scale, _scale);
        g.Clear(Fond);

        using (GraphicsPath border = Program.RoundRect(
            new RectangleF(0.5f, 0.5f, LogicalWidth - 1f, LogicalHeight - 1f), 24f))
        using (Pen borderPen = new Pen(Contour, 1f))
        {
            g.DrawPath(borderPen, border);
        }

        DrawControl(g, _btnMin, _hoverMin, false);
        DrawControl(g, _btnClose, _hoverClose, true);

        bool failed = _error.Length > 0;
        bool done = !failed && _finished;
        float time = (float)_clock.Elapsed.TotalSeconds;
        DrawLogo(g, time, failed, done);

        string title;
        string detail;
        if (failed)
        {
            title = "Téléchargement impossible";
            detail = _error;
        }
        else if (_progress >= 100)
        {
            title = "Téléchargement terminé";
            detail = _stage >= 2 ? "Installation de Sigma sur ce PC…" : "Vérification de l'empreinte SHA-256…";
        }
        else
        {
            title = "Téléchargement en cours...";
            detail = _total > 0
                ? Megabytes(_received) + " sur " + Megabytes(_total) + "  ·  " + _progress + " %"
                : "Connexion à GitHub…";
        }
        DrawCentered(g, title, 22f, FontStyle.Regular, Texte, new RectangleF(32f, 218f, 456f, 34f));
        DrawCentered(g, detail, 13f, FontStyle.Regular, failed ? Rouge : Doux,
                     new RectangleF(40f, 254f, 440f, failed ? 44f : 22f));

        DrawBar(g, time, failed);
        DrawSteps(g, failed, done);

        if (failed)
        {
            using (GraphicsPath path = Program.RoundRect(_btnRetry, 20f))
            using (SolidBrush brush = new SolidBrush(_hoverRetry ? Color.FromArgb(106, 159, 247) : Accent))
            {
                g.FillPath(brush, path);
            }
            DrawCentered(g, "Réessayer", 14f, FontStyle.Bold, Color.White, _btnRetry);
        }
        else
        {
            DrawCentered(g, "Installé pour ton compte, sans droits administrateur.", 12f,
                         FontStyle.Regular, Doux, new RectangleF(32f, 384f, 456f, 20f));
        }
    }

    private static string Megabytes(long bytes)
    {
        return (bytes / 1048576.0).ToString("0.0") + " Mo";
    }

    private static void DrawCentered(Graphics g, string text, float size, FontStyle style, Color color, RectangleF area)
    {
        using (Font font = new Font("Segoe UI", size, style, GraphicsUnit.Pixel))
        using (SolidBrush brush = new SolidBrush(color))
        using (StringFormat format = new StringFormat())
        {
            format.Alignment = StringAlignment.Center;
            format.LineAlignment = StringAlignment.Center;
            format.Trimming = StringTrimming.EllipsisCharacter;
            g.DrawString(text, font, brush, area, format);
        }
    }

    private void DrawLogo(Graphics g, float time, bool failed, bool done)
    {
        // arrivee douce du logo, puis un anneau qui tourne tant que ca travaille
        float entry = 1f - (float)Math.Pow(1f - Math.Min(1f, time / 0.6f), 4);
        float size = 80f * (0.85f + 0.15f * entry);
        RectangleF ring = new RectangleF(200f, 76f, 120f, 120f);
        using (Pen track = new Pen(Surface, 3f))
        {
            g.DrawEllipse(track, ring);
        }
        Color color = failed ? Rouge : done ? Vert : Accent;
        using (Pen arc = new Pen(color, 3f))
        {
            arc.StartCap = LineCap.Round;
            arc.EndCap = LineCap.Round;
            if (failed || done) g.DrawEllipse(arc, ring);
            else g.DrawArc(arc, ring, (time * 260f) % 360f, 70f + 40f * (float)Math.Sin(time * 2.4f));
        }
        if (_logo != null)
        {
            g.DrawImage(_logo, new RectangleF(260f - size / 2f, 136f - size / 2f, size, size));
        }
    }

    private void DrawBar(Graphics g, float time, bool failed)
    {
        RectangleF track = new RectangleF(72f, 302f, 376f, 4f);
        using (GraphicsPath path = Program.RoundRect(track, 2f))
        using (SolidBrush brush = new SolidBrush(Surface))
        {
            g.FillPath(brush, path);
        }
        if (failed || _shown <= 0f) return;
        float width = Math.Max(4f, track.Width * Math.Min(100f, _shown) / 100f);
        using (GraphicsPath path = Program.RoundRect(new RectangleF(track.X, track.Y, width, track.Height), 2f))
        using (SolidBrush brush = new SolidBrush(Accent))
        {
            g.FillPath(brush, path);
        }
    }

    private void DrawSteps(Graphics g, bool failed, bool done)
    {
        for (int i = 0; i < Etapes.Length; i++)
        {
            float x = 72f + i * 126f;
            bool complete = done || i < _stage;
            bool active = !done && i == _stage;
            Color dot = complete ? Vert : active ? (failed ? Rouge : Accent) : Contour;
            using (SolidBrush brush = new SolidBrush(dot))
            {
                g.FillEllipse(brush, x + 58f, 325f, 8f, 8f);
            }
            DrawCentered(g, Etapes[i], 12f, active ? FontStyle.Bold : FontStyle.Regular,
                         active || complete ? Texte : Doux, new RectangleF(x, 338f, 124f, 20f));
        }
    }

    private void DrawControl(Graphics g, RectangleF rect, bool hover, bool close)
    {
        if (hover)
        {
            Color background = close
                ? Color.FromArgb(64, 234, 67, 53)
                : Color.FromArgb(24, 255, 255, 255);
            using (SolidBrush brush = new SolidBrush(background))
            {
                g.FillEllipse(brush, rect);
            }
        }
        Color ink = hover ? (close ? Rouge : Texte) : Doux;
        using (Pen pen = new Pen(ink, 1.6f))
        {
            pen.StartCap = LineCap.Round;
            pen.EndCap = LineCap.Round;
            float cx = rect.X + rect.Width / 2f;
            float cy = rect.Y + rect.Height / 2f;
            if (close)
            {
                g.DrawLine(pen, cx - 5f, cy - 5f, cx + 5f, cy + 5f);
                g.DrawLine(pen, cx + 5f, cy - 5f, cx - 5f, cy + 5f);
            }
            else
            {
                g.DrawLine(pen, cx - 6f, cy, cx + 6f, cy);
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
            Post(delegate { _progress = 100; _stage = 2; });
            Thread.Sleep(450);
            if (_cancel) return;
            InstallAndLaunch();
            if (_cancel) return;
            _finished = true;
            CleanupTemp();
            Thread.Sleep(700);  // le temps de voir que tout est pret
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
                            long got = received;
                            long expectedSize = total;
                            int percent = (int)(received * 100 / total);
                            if (percent > 99) percent = 99;
                            if (percent != last)
                            {
                                last = percent;
                                int value = percent;
                                Post(delegate { _progress = value; _received = got; _total = expectedSize; });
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
            Post(delegate { _progress = 100; _stage = 1; });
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
        if (disposing)
        {
            _anim.Dispose();
            if (_logo != null) _logo.Dispose();
        }
        base.Dispose(disposing);
    }
}

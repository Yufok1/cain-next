using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Windows.Forms;

internal static class Launcher {
    private static string ApplicationFolder() {
        string adjacent = AppDomain.CurrentDomain.BaseDirectory;
        if (File.Exists(Path.Combine(adjacent, "launch.ps1")) &&
            File.Exists(Path.Combine(adjacent, "cain", "app.py")) &&
            File.Exists(Path.Combine(adjacent, "run.py"))) {
            return adjacent;
        }
        var assembly = Assembly.GetExecutingAssembly();
        using (var payload = assembly.GetManifestResourceStream("Cain.application.zip"))
        using (var hash = SHA256.Create()) {
            string version = BitConverter.ToString(hash.ComputeHash(payload)).Replace("-", "");
            string cache = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                        "Cain", "app");
            string folder = Path.Combine(cache, version);
            if (Directory.Exists(folder)) return folder;
            Directory.CreateDirectory(cache);
            string staging = Path.Combine(cache, Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(staging);
            try {
                payload.Position = 0;
                using (var zip = new ZipArchive(payload, ZipArchiveMode.Read)) {
                    zip.ExtractToDirectory(staging);
                }
                // The existing setup creates a shortcut to Cain.exe in its own folder.
                File.Copy(assembly.Location, Path.Combine(staging, "Cain.exe"));
                try { Directory.Move(staging, folder); }
                catch (IOException) { if (!Directory.Exists(folder)) throw; }
            } finally {
                if (Directory.Exists(staging)) Directory.Delete(staging, true);
            }
            return folder;
        }
    }

    [STAThread]
    private static void Main() {
        try {
            string folder = ApplicationFolder();
            string script = Path.Combine(folder, "launch.ps1");
            var start = new ProcessStartInfo();
            start.FileName = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System),
                                          @"WindowsPowerShell\v1.0\powershell.exe");
            start.Arguments = "-NoProfile -ExecutionPolicy Bypass -File \"" + script + "\"";
            start.WorkingDirectory = folder;
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            Process.Start(start);
        } catch (Exception ex) {
            MessageBox.Show("Cain could not start. " + ex.Message, "Cain");
        }
    }
}

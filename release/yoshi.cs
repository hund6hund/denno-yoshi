// 電脳余師.exe: opens the window with the Python that came along. A file dropped on it is handed over.
using System; using System.Diagnostics; using System.IO; using System.Reflection; using System.Text; using System.Windows.Forms;
[assembly: AssemblyTitle("電脳余師")] [assembly: AssemblyProduct("電脳余師")] [assembly: AssemblyVersion("1.0.1.0")] [assembly: AssemblyFileVersion("1.0.1.0")]
static class Yoshi {
  static string Quote(string s) {  // as Windows programs take their words apart again
    var b = new StringBuilder("\""); int n = 0;
    foreach (char c in s) { if (c == '\\') { n++; continue; } b.Append('\\', c == '"' ? 2 * n + 1 : n).Append(c); n = 0; }
    return b.Append('\\', 2 * n).Append('"').ToString();
  }
  [STAThread] static int Main(string[] args) {
    string home = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "viewer"), python = Path.Combine(home, @".venv\Scripts\pythonw.exe"); var a = new StringBuilder("app.py");
    foreach (string x in args) a.Append(' ').Append(Quote(File.Exists(x) ? Path.GetFullPath(x) : x));
    try { Process.Start(new ProcessStartInfo(python, a.ToString()) { WorkingDirectory = home, UseShellExecute = false }); return 0; }
    catch (Exception e) { MessageBox.Show("電脳余師を開けませんでした。\n" + e.Message, "電脳余師"); return 1; }
  }
}

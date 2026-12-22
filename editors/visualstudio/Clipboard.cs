namespace DThorga.EditorLink;

using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;

/// <summary>
/// Puts text on the Windows clipboard. VisualStudio.Extensibility (17.14) offers an out-of-process extension no clipboard, and
/// .NET's own needs a window toolkit this extension does not load, so this asks Windows itself.
/// </summary>
internal static class Clipboard
{
    private const uint UnicodeText = 13;
    private const uint Moveable = 0x0002;
    private const int Tries = 10;

    /// <summary>Copies the text; throws <see cref="Win32Exception"/> when another program keeps the clipboard.</summary>
    public static async Task SetTextAsync(string text, CancellationToken cancellationToken)
    {
        for (int left = Tries; ; left--)
        {
            // Open to close runs without a pause: the clipboard belongs to the thread that opened it.
            int error = TrySetText(text);
            if (error == 0)
            {
                return;
            }

            if (left <= 1)
            {
                throw new Win32Exception(error);
            }

            await Task.Delay(50, cancellationToken);
        }
    }

    /// <summary>0 when it was copied, else Windows' error.</summary>
    private static int TrySetText(string text)
    {
        if (!OpenClipboard(IntPtr.Zero))
        {
            return ErrorNow();
        }

        IntPtr memory = IntPtr.Zero;
        try
        {
            char[] characters = (text + '\0').ToCharArray();
            memory = GlobalAlloc(Moveable, (nuint)(characters.Length * sizeof(char)));
            IntPtr start = memory == IntPtr.Zero ? IntPtr.Zero : GlobalLock(memory);
            if (start == IntPtr.Zero)
            {
                return ErrorNow();
            }

            Marshal.Copy(characters, 0, start, characters.Length);
            GlobalUnlock(memory);
            if (!EmptyClipboard() || SetClipboardData(UnicodeText, memory) == IntPtr.Zero)
            {
                return ErrorNow();
            }

            memory = IntPtr.Zero; // Windows owns it now.
            return 0;
        }
        finally
        {
            if (memory != IntPtr.Zero)
            {
                GlobalFree(memory);
            }

            CloseClipboard();
        }
    }

    private static int ErrorNow() => Marshal.GetLastWin32Error() is int error and not 0 ? error : -1;

    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool OpenClipboard(IntPtr owner);

    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool CloseClipboard();

    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool EmptyClipboard();

    [DllImport("user32.dll", SetLastError = true)]
    private static extern IntPtr SetClipboardData(uint format, IntPtr memory);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern IntPtr GlobalAlloc(uint flags, nuint bytes);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern IntPtr GlobalLock(IntPtr memory);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool GlobalUnlock(IntPtr memory);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern IntPtr GlobalFree(IntPtr memory);
}

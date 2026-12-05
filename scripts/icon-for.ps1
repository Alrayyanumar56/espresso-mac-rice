# Extract one 256px icon: icon-for.ps1 -Path <exe|lnk|url|folder> -Out <png>
param([Parameter(Mandatory)][string]$Path, [Parameter(Mandatory)][string]$Out)
Add-Type -ReferencedAssemblies System.Drawing @'
using System; using System.Drawing; using System.Drawing.Imaging; using System.Runtime.InteropServices;
public static class EspressoIcons {
  [ComImport, Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IShellItemImageFactory { [PreserveSig] int GetImage(SIZE size, int flags, out IntPtr phbm); }
  [StructLayout(LayoutKind.Sequential)] struct SIZE { public int cx, cy; public SIZE(int x,int y){cx=x;cy=y;} }
  [DllImport("shell32.dll", CharSet=CharSet.Unicode, PreserveSig=false)]
  static extern void SHCreateItemFromParsingName(string path, IntPtr pbc, [MarshalAs(UnmanagedType.LPStruct)] Guid riid, out IShellItemImageFactory ppv);
  [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr h);
  [StructLayout(LayoutKind.Sequential)] struct BITMAP { public int bmType, bmWidth, bmHeight, bmWidthBytes; public short bmPlanes, bmBitsPixel; public IntPtr bmBits; }
  [DllImport("gdi32.dll")] static extern int GetObject(IntPtr h, int c, out BITMAP bm);
  public static void Save(string src, string dst, int size) {
    IShellItemImageFactory f; SHCreateItemFromParsingName(src, IntPtr.Zero, new Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b"), out f);
    IntPtr hb; int hr = f.GetImage(new SIZE(size,size), 0x1 | 0x4, out hb); if (hr != 0) throw new Exception("hr " + hr);
    BITMAP bm; GetObject(hb, Marshal.SizeOf(typeof(BITMAP)), out bm);
    var bmp = new Bitmap(bm.bmWidth, bm.bmHeight, PixelFormat.Format32bppArgb);
    var data = bmp.LockBits(new Rectangle(0,0,bm.bmWidth,bm.bmHeight), ImageLockMode.WriteOnly, PixelFormat.Format32bppArgb);
    int stride = bm.bmWidthBytes; byte[] buf = new byte[stride*bm.bmHeight]; Marshal.Copy(bm.bmBits, buf, 0, buf.Length);
    for (int y=0; y<bm.bmHeight; y++) Marshal.Copy(buf, (bm.bmHeight-1-y)*stride, data.Scan0 + y*data.Stride, Math.Min(stride, data.Stride));
    bmp.UnlockBits(data); bmp.Save(dst, ImageFormat.Png); bmp.Dispose(); DeleteObject(hb);
  }
}
'@
New-Item -ItemType Directory -Force (Split-Path $Out) | Out-Null
[EspressoIcons]::Save($Path, $Out, 256)

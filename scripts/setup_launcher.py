"""EspressoSetup.exe: opens a PowerShell window that runs the official one-line installer
(install.ps1 from the GitHub repo). Built with PyInstaller --onefile --console."""
import subprocess

URL = "https://raw.githubusercontent.com/Alrayyanumar56/espresso-mac-rice/main/install.ps1"
CMD = ("$Host.UI.RawUI.WindowTitle='Espresso Mac Rice Setup'; "
       "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; "
       f"irm '{URL}' | iex")

if __name__ == "__main__":
    subprocess.call(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-NoExit", "-Command", CMD])

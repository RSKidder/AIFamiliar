# Creates "Familiar" shortcuts (in this folder and on the Desktop)
# that start the companion without a console window.
$root = $PSScriptRoot
& "$root\.venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, r'$root'); from PySide6.QtWidgets import QApplication; app = QApplication([]); from familiar.art import make_sprite; from familiar.config import load_settings, load_identity; make_sprite(load_identity(load_settings()), 256).icon(256).save(r'$root\assets\icon.ico')"
$shell = New-Object -ComObject WScript.Shell
foreach ($dir in @($root, [Environment]::GetFolderPath('Desktop'))) {
    $lnk = $shell.CreateShortcut((Join-Path $dir 'Familiar.lnk'))
    $lnk.TargetPath = "$root\.venv\Scripts\pythonw.exe"
    $lnk.Arguments = "`"$root\main.py`""
    $lnk.WorkingDirectory = $root
    $lnk.IconLocation = "$root\assets\icon.ico"
    $lnk.Description = 'Familiar: a Claude-powered desktop companion'
    $lnk.Save()
    Write-Output "Shortcut: $(Join-Path $dir 'Familiar.lnk')"
}

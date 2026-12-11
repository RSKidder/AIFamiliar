# Creates "Claude Companion" shortcuts (in this folder and on the Desktop)
# that start the companion without a console window.
$root = $PSScriptRoot
& "$root\.venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, r'$root'); from PySide6.QtWidgets import QApplication; app = QApplication([]); from companion.app import app_icon; app_icon().pixmap(256, 256).save(r'$root\assets\icon.ico')"
$shell = New-Object -ComObject WScript.Shell
foreach ($dir in @($root, [Environment]::GetFolderPath('Desktop'))) {
    $lnk = $shell.CreateShortcut((Join-Path $dir 'Claude Companion.lnk'))
    $lnk.TargetPath = "$root\.venv\Scripts\pythonw.exe"
    $lnk.Arguments = "`"$root\main.py`""
    $lnk.WorkingDirectory = $root
    $lnk.IconLocation = "$root\assets\icon.ico"
    $lnk.Description = 'Claude, as a dandelion on your desktop'
    $lnk.Save()
    Write-Output "Shortcut: $(Join-Path $dir 'Claude Companion.lnk')"
}

@echo off
cd /d "%~dp0"
echo Instalujem zavislosti...
python -m pip install -r requirements.txt
if not exist config.json copy config.example.json config.json
echo Vytvaram odkaz na ploche...
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Skolsky asistent.lnk'); $s.TargetPath='%~dp0Školský asistent.bat'; $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; $s.Save()"
echo.
echo Hotovo. Otvor config.json a dopln meno a heslo do EduPage.
notepad config.json

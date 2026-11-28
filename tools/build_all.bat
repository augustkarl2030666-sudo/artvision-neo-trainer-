@echo off
REM Ein-Klick-Bau der DartVision NEO Trainer Windows-Setup-EXE.
REM Voraussetzungen: Python 3.10+ im PATH, optional Inno Setup 6 (ISCC.exe im PATH).
setlocal
cd /d "%~dp0.."

echo == [1/3] Virtuelle Umgebung und Abhaengigkeiten ==
if not exist .venv (
  python -m venv .venv || goto :error
)
call .venv\Scripts\activate.bat || goto :error
python -m pip install --upgrade pip || goto :error
pip install -r requirements.txt || goto :error

echo == [2/3] EXE bauen (Tests laufen automatisch) ==
python tools\build_exe.py || goto :error

echo == [3/3] Setup-EXE bauen ==
where iscc >nul 2>nul
if %errorlevel%==0 (
  iscc tools\installer.iss || goto :error
  echo FERTIG: dist\installer\DartVisionTrainer-Setup.exe
) else (
  echo Inno Setup nicht gefunden - nur portable EXE gebaut: dist\DartVisionTrainer\DartVisionTrainer.exe
  echo Inno Setup 6 installieren und erneut ausfuehren, um die Setup-EXE zu erhalten.
)
exit /b 0

:error
echo BUILD FEHLGESCHLAGEN ^(siehe Ausgaben oben^)
exit /b 1

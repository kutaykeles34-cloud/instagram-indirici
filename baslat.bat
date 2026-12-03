@echo off
chcp 65001 >nul
title Instagram Indirici
cd /d "%~dp0"

set PY=
where py >nul 2>&1 && set PY=py
if not defined PY (
  python -c "import sys" >nul 2>&1 && set PY=python
)
if not defined PY (
  echo.
  echo  [HATA] Python bulunamadi!
  echo  1^) https://www.python.org/downloads/ adresinden Python indirin
  echo  2^) Kurulumun ILK ekraninda "Add python.exe to PATH" kutusunu ISARETLEYIN
  echo  3^) Kurulum bitince bu dosyayi tekrar calistirin
  echo.
  start "" https://www.python.org/downloads/
  pause
  exit /b
)

echo  Gerekli paketler kuruluyor / guncelleniyor (ilk seferde 1-2 dakika surebilir)...
%PY% -m pip install -q -U -r requirements.txt
if errorlevel 1 (
  echo.
  echo  [HATA] Paketler kurulamadi. Internet baglantinizi kontrol edin.
  pause
  exit /b
)

%PY% app.py
echo.
echo  Program durdu. Yukaridaki hata mesajini kontrol edin.
pause

@echo off
setlocal enabledelayedexpansion

REM --- Configuration ---
set "base_dir=%~dp0"
set "inputfolder=%base_dir%OUTPUT"
set "outputfolder=%base_dir%COMPRESS"

REM Ensure COMPRESS folder exists
if not exist "%outputfolder%" mkdir "%outputfolder%"

for %%F in ("%inputfolder%\*.pdf") do (
    echo Optimizing "%%F"...
    set "filename=%%~nF"
    set "outfile=%outputfolder%\!filename!.pdf"  REM Keep original filename
    
    REM Use Ghostscript for compression
    gswin64c.exe -sDEVICE=pdfwrite -dCompatibilityLevel=1.4 -dNOPAUSE -dQUIET -dBATCH -sOutputFile="!outfile!" "%%F"
    
    echo Done: !outfile!
)
echo.
echo All PDFs have been optimized.
pause

@echo off
cd /d "%USERPROFILE%\Desktop\TYPST"

:: Activate the virtual environment
cd TYPST_CODE
call venv\Scripts\activate

:: Run the Python script
python app.py

:: Deactivate virtual environment after execution
deactivate

:: Pause to keep the window open (optional)
pause

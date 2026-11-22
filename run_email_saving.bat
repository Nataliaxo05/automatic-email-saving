@echo off
:: Change working directory to the directory where this batch script lives
cd /d "%~dp0"

:: Execute Python script
python main.py >> email_saving.log 2>&1

@echo off
rem IELTS HTML exams: starts the local server (127.0.0.1) and opens the list in the browser.
cd /d "%~dp0"
python "scripts\exam_server.py" --open
if errorlevel 1 pause

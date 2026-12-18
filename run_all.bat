@echo off
python -I -B "%~dp0run_all.py" %*
exit /b %errorlevel%

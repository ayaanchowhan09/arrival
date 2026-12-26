@echo off
rem Usage: update name.zip   (unpacks a zip from Downloads over this project)
tar -xf "%USERPROFILE%\Downloads\%~1" -C "%~dp0.."
if errorlevel 1 (echo Update failed) else (echo Project updated)

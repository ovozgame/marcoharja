@echo off
chcp 65001 >nul
title Panel Marcoharja
"%~dp0.venv\Scripts\python.exe" "%~dp0jalankan.py" panel

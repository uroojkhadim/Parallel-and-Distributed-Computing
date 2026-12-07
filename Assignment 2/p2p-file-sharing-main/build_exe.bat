@echo off
echo Building LANShare executable with PyInstaller...
pyinstaller --clean LANShare.spec
echo Build complete. Output: dist\LANShare.exe

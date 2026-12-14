@echo off
REM Build the original games' recorder into bin\ (test-only, never shipped):
REM   SourceRecorder.dll  a 32-bit plugin FOSE (Fallout 3) and NVSE (New Vegas) both load
REM See: docs/fork/fo4_source_recording_plan.md#gaps

setlocal
call "%~dp0..\common\msvc.bat" x86
if errorlevel 1 exit /b 1
cd /d "%~dp0"
if not exist obj mkdir obj
if not exist bin mkdir bin

echo [build] compiling SourceRecorder...
cl /nologo /c /EHsc /std:c++17 /O2 /MT /W3 /DNDEBUG /D_CRT_SECURE_NO_WARNINGS recorder.cpp events.cpp case.cpp /Fo:obj\
if errorlevel 1 exit /b 1
link /nologo /DLL /MACHINE:X86 /OUT:bin\SourceRecorder.dll obj\recorder.obj obj\events.obj obj\case.obj kernel32.lib user32.lib
if errorlevel 1 exit /b 1
echo [build] OK -^> %~dp0bin
endlocal

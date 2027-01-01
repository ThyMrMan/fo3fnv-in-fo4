@echo off
REM Build F3NV.dll (F4SE plugin, Fallout4.exe 1.11.240) into ..\dist.
REM
REM Needs F4SE 0.7.9's source and ianpatt's common, built as static libraries
REM (docs/fork/fo4_condition.md#plugin-build). F4SE_ROOT and COMMON_ROOT
REM default to the tools_ext folder beside the checkout (or beside the main
REM checkout, from a worktree under .claude\worktrees).

setlocal
call "%~dp0..\common\msvc.bat"
if errorlevel 1 exit /b 1
if not defined TOOLS_EXT for %%I in ("%~dp0..\..\..\tools_ext") do if exist "%%~fI" set TOOLS_EXT=%%~fI
if not defined TOOLS_EXT for %%I in ("%~dp0..\..\..\..\..\..\tools_ext") do if exist "%%~fI" set TOOLS_EXT=%%~fI
if not defined TOOLS_EXT (
    echo [build] ERROR: no tools_ext beside the checkout; set TOOLS_EXT
    exit /b 1
)
set F4SE_ROOT=%TOOLS_EXT%\f4se_src\f4se-0.7.9
set COMMON_ROOT=%TOOLS_EXT%\extern

cd /d "%~dp0"
if not exist obj mkdir obj
del /q obj\*.obj 2>nul

echo [build] compiling F3NV...
cl /nologo /c /EHsc /std:c++17 /O2 /MT /W3 /DNDEBUG /DRUNTIME /DNOMINMAX /D_CRT_SECURE_NO_WARNINGS ^
   /I"%F4SE_ROOT%" /I"%COMMON_ROOT%\include" /FI"common/IPrefix.h" plugin.cpp gfx.cpp talk.cpp thing_lines.cpp pipboy_light.cpp damage.cpp hits.cpp hardcore.cpp runlog.cpp child_combat.cpp player_scale.cpp pickup.cpp flee.cpp vats.cpp hello.cpp crime.cpp converted.cpp kill_xp.cpp companion.cpp addiction.cpp perk_list.cpp mine_xp.cpp head.cpp locks.cpp barter.cpp pipboy.cpp barks.cpp wait_travel.cpp sleeper.cpp weight.cpp detection.cpp extender.cpp extender_traits.cpp extender_io.cpp events.cpp crosshair.cpp cell_refs.cpp input.cpp texts.cpp quest_items.cpp auxvar.cpp lod_toggle.cpp compass.cpp water.cpp knockdown.cpp kill_push.cpp factions.cpp busy.cpp unarmed_moves.cpp equip_speed.cpp quest_fail.cpp quest_restart.cpp activation.cpp message_box.cpp arrays.cpp names.cpp sounds.cpp chats.cpp music.cpp checks.cpp places.cpp sneak.cpp scene3d.cpp /Fo:obj\
if errorlevel 1 (
    echo [build] ERROR: F3NV compilation failed
    exit /b 1
)
link /nologo /DLL /OUT:..\dist\F3NV.dll /IMPLIB:obj\F3NV.lib obj\*.obj ^
     "%F4SE_ROOT%\build\f4se\Release\f4se_1_11_240.lib" ^
     "%F4SE_ROOT%\build\f4se\f4se_common\Release\f4se_common.lib" ^
     "%COMMON_ROOT%\lib\common.lib" kernel32.lib user32.lib shell32.lib ole32.lib advapi32.lib comdlg32.lib /LTCG
if errorlevel 1 (
    echo [build] ERROR: F3NV link failed
    exit /b 1
)
echo [build] OK -^> %~dp0..\dist\F3NV.dll
endlocal

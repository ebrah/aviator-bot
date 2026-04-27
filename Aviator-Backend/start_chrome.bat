@echo off
echo ============================================================
echo   Launching Chrome with Remote Debugging Enabled
echo ============================================================
echo.
echo   After Chrome opens, navigate to SportyBet Aviator game.
echo   Then run: python bot.py
echo.
echo ============================================================

start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="%TEMP%\chrome-debug-profile" https://www.sportybet.com/tz/games

echo Chrome launched! You can close this window.
pause

@echo off
setlocal
echo Installing SmartCare AI development dependencies...

if not exist "backend\.venv\Scripts\python.exe" (
  python -m venv backend\.venv
  if errorlevel 1 exit /b 1
)
call backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if errorlevel 1 exit /b 1

pushd frontend
call npm install
if errorlevel 1 (
  popd
  exit /b 1
)
popd

echo.
echo Setup complete.
echo Copy backend\.env.example to backend\.env and set a private JWT_SECRET.
echo Start the API with start-backend.bat and the UI with start-frontend.bat.
endlocal

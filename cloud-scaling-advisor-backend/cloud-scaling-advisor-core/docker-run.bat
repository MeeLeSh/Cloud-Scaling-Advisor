@echo off
rem Builds the image, starts the container in background and checks the API.
rem Everything is also written to docker-run.log next to this file.
cd /d "%~dp0"
set LOG=docker-run.log

echo === docker version > %LOG%
docker version >> %LOG% 2>&1
if errorlevel 1 (
    echo Docker is not running. Start Docker Desktop and try again.
    echo Docker is not running >> %LOG%
    pause
    exit /b 1
)

echo Building and starting the container, the first build takes a few minutes...
echo === docker compose up >> %LOG%
docker compose up --build -d >> %LOG% 2>&1
if errorlevel 1 (
    echo Build or start FAILED. See %LOG%
    pause
    exit /b 1
)

echo Waiting for the API to start...
timeout /t 15 /nobreak > nul

echo === docker compose ps >> %LOG%
docker compose ps >> %LOG% 2>&1
echo === health >> %LOG%
curl -s http://localhost:8000/api/health >> %LOG% 2>&1
echo. >> %LOG%
echo === models >> %LOG%
curl -s http://localhost:8000/api/models >> %LOG% 2>&1
echo. >> %LOG%
echo === container logs >> %LOG%
docker compose logs --tail 30 >> %LOG% 2>&1

echo.
curl -s http://localhost:8000/api/health
echo.
echo If you see {"status":"ok"} above, open http://localhost:8000/docs
echo To stop the container: docker compose down
pause

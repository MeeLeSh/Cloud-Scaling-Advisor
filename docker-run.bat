@echo off
rem Builds and starts the whole application: backend (core) and web UI.
rem Everything is also written to docker-run.log next to this file.
cd /d "%~dp0"
set LOG=docker-run.log

echo === docker version > %LOG%
docker version >> %LOG% 2>&1
if errorlevel 1 (
    echo Docker is not running. Start Docker Desktop and try again.
    pause
    exit /b 1
)

rem Stop the backend-only container if it is running: it holds port 8000.
docker compose -f cloud-scaling-advisor-backend\cloud-scaling-advisor-core\compose.yaml down >> %LOG% 2>&1

echo Building and starting, the first build takes a few minutes...
echo === docker compose up >> %LOG%
docker compose up --build -d >> %LOG% 2>&1
if errorlevel 1 (
    echo Build or start FAILED. See %LOG%
    pause
    exit /b 1
)

echo Waiting for the services to start...
timeout /t 15 /nobreak > nul

echo === docker compose ps >> %LOG%
docker compose ps >> %LOG% 2>&1
echo === api through web (nginx) >> %LOG%
curl -s http://localhost:8080/api/health >> %LOG% 2>&1
echo. >> %LOG%
echo === web page >> %LOG%
curl -s -o nul -w "http %%{http_code}" http://localhost:8080/ >> %LOG% 2>&1
echo. >> %LOG%
echo === logs >> %LOG%
docker compose logs --tail 20 >> %LOG% 2>&1

echo.
curl -s http://localhost:8080/api/health
echo.
echo If you see {"status":"ok"} above, the browser will open http://localhost:8080
echo To stop: docker compose down
start "" http://localhost:8080
pause

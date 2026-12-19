import asyncio
import os
import sys
import time
import re
import webbrowser
import subprocess
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse

from contextlib import asynccontextmanager


@asynccontextmanager
async def _lifespan(app):
    # Start telemetry loop
    task = asyncio.create_task(telemetry_broadcast_loop())
    # Auto-start J.A.R.V.I.S on boot
    await start_jarvis()
    # Open default browser after a brief delay to let server initialize
    async def _open_browser():
        await asyncio.sleep(1.5)
        webbrowser.open("http://localhost:8888/")
    browser_task = asyncio.create_task(_open_browser())
    yield
    task.cancel()
    browser_task.cancel()
    kill_jarvis_process()


app = FastAPI(title="J.A.R.V.I.S // Cognitive Operations Console Bridge", lifespan=_lifespan)

# Global process management
jarvis_process = None
jarvis_status = "offline"
uptime_start = None
websocket_clients = set()

# Clean up ANSI escape sequences
ANSI_ESCAPE = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')

def strip_ansi(text: str) -> str:
    return ANSI_ESCAPE.sub('', text)

def classify_line(line: str) -> dict:
    """
    Classifies raw stdout/stderr from J.A.R.V.I.S process to route to Conversation vs Logs.
    """
    clean = strip_ansi(line).strip()
    
    # 1. Ignore prompt echo and input lines to keep UI clean
    if clean.startswith("INPUT >") or clean == "INPUT >" or not clean:
        return None
        
    # 2. Check if JARVIS spoken output
    if clean.startswith("JARVIS:"):
        content = clean.replace("JARVIS:", "").strip()
        # Magenta color (represented as [95m in ANSI) means it's a VERONICA proactive message
        if "[95m" in line or "veronica" in content.lower() or "sir," in content.lower():
            return {
                "type": "veronica",
                "level": "info",
                "content": content
            }
        else:
            return {
                "type": "jarvis",
                "level": "info",
                "content": content
            }
            
    # 3. Check if Sandbox event
    if "[Sandbox]" in clean:
        level = "info"
        if "FAILED" in clean or "Rejection" in clean or "blocked" in clean:
            level = "error"
        elif "PASSED" in clean:
            level = "success"
        return {
            "type": "log",
            "level": level,
            "content": clean
        }

    # 4. Check if standard system headers
    if clean.startswith("===") or "using python:" in clean.lower() or "system going offline" in clean.lower():
        return {
            "type": "system",
            "level": "info",
            "content": clean
        }

    # 5. Fallback logs classification based on keywords
    lower = clean.lower()
    level = "info"
    if "[error]" in lower or "error:" in lower or "[crit]" in lower or "exception" in lower:
        level = "error"
    elif "[warning]" in lower or "warning:" in lower or "[warn]" in lower:
        level = "warning"
    elif "[debug]" in lower or "debug:" in lower:
        level = "debug"
    elif "success" in lower or "passed" in lower:
        level = "success"
        
    return {
        "type": "log",
        "level": level,
        "content": clean
    }

async def broadcast_ws(message: dict):
    if not websocket_clients:
        return
    dead_clients = set()
    for client in websocket_clients:
        try:
            await client.send_json(message)
        except Exception:
            dead_clients.add(client)
    for dead in dead_clients:
        websocket_clients.remove(dead)

async def read_stream(stream, stream_name: str):
    """Asynchronously reads stdout/stderr line-by-line and broadcasts to WS."""
    while True:
        line = await stream.readline()
        if not line:
            break
        decoded = line.decode("utf-8", errors="ignore")
        classified = classify_line(decoded)
        if classified:
            classified["timestamp"] = time.time()
            classified["stream"] = stream_name
            await broadcast_ws(classified)

def _jarvis_launch_command() -> list:
    """Build an absolute-path launch command for the JARVIS engine.

    Prefers the project venv python running jarvis.py directly (works from any
    CWD and never leaves a hidden cmd.exe behind). Falls back to run_jarvis.bat.
    """
    project_dir = os.path.dirname(os.path.abspath(__file__))
    venv_python = os.path.join(project_dir, ".venv", "Scripts", "python.exe")
    jarvis_py = os.path.join(project_dir, "jarvis.py")
    if os.path.exists(venv_python) and os.path.exists(jarvis_py):
        return [venv_python, jarvis_py]
    # Fallback: the batch wrapper (absolute path so CWD does not matter)
    return [os.path.join(project_dir, "run_jarvis.bat")]


async def manage_jarvis_subprocess():
    """Monitors the subprocess lifetime and restarts or terminates it cleanly."""
    global jarvis_process, jarvis_status, uptime_start
    try:
        jarvis_status = "starting"
        uptime_start = time.time()
        
        env = {**os.environ, "JARVIS_NO_PAUSE": "1"}
        jarvis_process = await asyncio.create_subprocess_exec(
            *_jarvis_launch_command(),
            cwd=os.path.dirname(os.path.abspath(__file__)),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        )
        
        # Create asynchronous tasks to read stdout and stderr
        asyncio.create_task(read_stream(jarvis_process.stdout, "stdout"))
        asyncio.create_task(read_stream(jarvis_process.stderr, "stderr"))
        
        jarvis_status = "active"
        
        # Wait for the process to exit
        await jarvis_process.wait()
    except Exception as e:
        print(f"Subprocess start failed: {e}")
    finally:
        jarvis_status = "offline"
        jarvis_process = None
        uptime_start = None

def kill_jarvis_process():
    """Kills the active J.A.R.V.I.S process tree recursively using taskkill on Windows."""
    global jarvis_process
    if jarvis_process and jarvis_process.pid:
        try:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(jarvis_process.pid)], capture_output=True)
            else:
                jarvis_process.terminate()
        except Exception as e:
            print(f"Error terminating process tree: {e}")
        finally:
            jarvis_process = None

async def start_jarvis():
    global jarvis_process, jarvis_status
    if jarvis_process is None:
        asyncio.create_task(manage_jarvis_subprocess())

async def stop_jarvis():
    kill_jarvis_process()

# Mount Static assets
static_path = os.path.join(os.path.dirname(__file__), "dashboard", "static")
app.mount("/static", StaticFiles(directory=static_path), name="static")

@app.get("/", response_class=HTMLResponse)
async def get_index():
    index_html = os.path.join(static_path, "index.html")
    with open(index_html, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    websocket_clients.add(websocket)
    
    # Send initial telemetry status
    uptime = time.time() - uptime_start if uptime_start else 0
    await websocket.send_json({
        "type": "telemetry",
        "data": {
            "uptime": uptime,
            "status": jarvis_status
        }
    })
    
    try:
        while True:
            data = await websocket.receive_json()
            action = data.get("action")
            
            if action == "command":
                cmd = data.get("data")
                if jarvis_process and jarvis_process.stdin:
                    # Send input into subprocess stdin
                    jarvis_process.stdin.write(f"{cmd}\n".encode("utf-8"))
                    await jarvis_process.stdin.drain()
            elif action == "start":
                await start_jarvis()
            elif action == "stop":
                await stop_jarvis()
                
    except WebSocketDisconnect:
        websocket_clients.remove(websocket)

async def telemetry_broadcast_loop():
    """Periodically broadcasts runtime uptime & state to all WS clients."""
    while True:
        if websocket_clients:
            uptime = time.time() - uptime_start if uptime_start else 0
            await broadcast_ws({
                "type": "telemetry",
                "data": {
                    "uptime": uptime,
                    "status": jarvis_status
                }
            })
        await asyncio.sleep(1.0)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8888, log_level="info")

# VISION: Desktop Perception Subsystem

## Overview
VISION is the sensory organ for JARVIS on the desktop environment. It operates as an isolated, asynchronous daemon process that continually monitors the host OS using native Windows APIs.

## Primary Modules
1. **Screen Monitor (`screen.py` & `monitor.py`):** Hooks into the Windows accessibility layer and window managers to passively determine what application is in the foreground, what tab is focused, and whether the user is actively engaging with the machine.
2. **OCR Engine (`ocr.py`):** Capable of grabbing screen regions and extracting raw text dynamically to feed context back to the JARVIS core.
3. **Accessibility Action Engine (`actions.py`):** Not just a passive observer, VISION can interact with UI elements programmatically (e.g., clicking specific buttons recognized by text) when JARVIS issues an automation request.
4. **AI Brain Bridge (`ai_brain.py` & `agent.py`):** Acts as the intermediary for transforming raw screen matrices and generic window titles into semantic descriptions ("User is reading Python documentation").

## Data Flow Pipeline

```mermaid
sequenceDiagram
    participant OS as Windows OS
    participant Monitor as VISION Monitor
    participant OCR as OCR Engine
    participant Agent as Perception Agent
    participant Bus as Event Bus
    
    loop Every 5 Seconds
        Monitor->>OS: Poll Active Window
        OS-->>Monitor: "Code.exe - main.py"
        Monitor->>OCR: Grab context region
        OCR-->>Monitor: "def hello_world():"
        
        Monitor->>Agent: Distill Context
        Agent-->>Monitor: {"intent": "coding", "language": "python"}
        
        Monitor->>Bus: Publish 'vision_signal'
    end
```

## Constraints & Privacy
VISION runs entirely locally. OCR is processed on-device. The engine is deliberately throttled to prevent massive CPU overhead, ensuring JARVIS remains performant. It does not record video or stream visual feeds to any remote server.

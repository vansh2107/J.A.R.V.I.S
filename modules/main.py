import sys
import os
import logging
import threading
import time
from core.orchestrator import orchestrator
from core.event_bus import bus
import msvcrt

# Setup logging
logging.basicConfig(level=logging.WARNING, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')

class Colors:
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BOLD = '\033[1m'
    END = '\033[0m'

def print_banner():
    print(f"\n{Colors.CYAN}{Colors.BOLD}" + "="*50)
    print(" J.A.R.V.I.S. MULTI-AGENT ARCHITECTURE")
    print("="*50 + f"{Colors.END}")
    print(f"STATUS: {Colors.GREEN}ONLINE{Colors.END}")

def live_input(prompt):
    print(f"{Colors.BOLD}{prompt}{Colors.END}", end="", flush=True)
    input_str = ""
    while True:
        if msvcrt.kbhit():
            char = msvcrt.getch()
            if char == b'\r': # Enter
                print()
                return input_str
            elif char == b'\x08': # Backspace
                if len(input_str) > 0:
                    input_str = input_str[:-1]
                    sys.stdout.write('\b \b')
                    sys.stdout.flush()
            else:
                try:
                    s = char.decode('utf-8')
                    input_str += s
                    sys.stdout.write(s)
                    sys.stdout.flush()
                except: pass
        time.sleep(0.01)

def main():
    print_banner()
    
    # Start Orchestrator
    orchestrator.start()
    
    # Initial greeting via Voice Agent
    orchestrator.route_task("say hello", {}) # Example trigger
    
    try:
        while True:
            user_input = live_input("INPUT > ").strip()
            if user_input.lower() in ['exit', 'quit', 'shutdown']:
                logging.info("Shutting down...")
                orchestrator.stop()
                break
            
            if user_input:
                orchestrator.route_task(user_input, {})
                
    except KeyboardInterrupt:
        orchestrator.stop()

if __name__ == "__main__":
    main()

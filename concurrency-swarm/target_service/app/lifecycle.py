import signal
from fastapi import FastAPI

def setup_lifecycle(app: FastAPI):
    # VULNERABLE: registers signal handler that sets a shutdown flag
    # Does NOT await in-flight requests or drain DB connections
    def handle_sigterm(signum, frame):
        app.state.shutting_down = True
        
    signal.signal(signal.SIGTERM, handle_sigterm)
    signal.signal(signal.SIGINT, handle_sigterm)

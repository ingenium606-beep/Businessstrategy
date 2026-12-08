# Vercel entry point - runs the same Agent 1 + Agent 2 code as project0127_server.py
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from project0127_server import H


class handler(H):
    pass

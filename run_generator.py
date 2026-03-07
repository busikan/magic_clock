#!/usr/bin/env python3
"""Run the healthStats track generator. Usage: python run_generator.py [-d 30] [-o healthStats/out.json] [--seed 42]"""
import sys
from pathlib import Path

# Run from magic_clock so lib is importable
root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))

# Import and run main
from lib.generate_random_track import main

if __name__ == "__main__":
    print("run_generator: calling generator main()", flush=True)
    main()
    print("run_generator: done", flush=True)

#!/usr/bin/env python3
"""
Run tests for the Local Mock Data + LLM State Inference implementation.
Usage: from magic_clock folder: python run_tests.py
"""
import sys
from pathlib import Path

# Add magic_clock as project root
root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))

import pytest
sys.exit(pytest.main(["-v", "--tb=short", "tests/test_local_mock_data.py"]))

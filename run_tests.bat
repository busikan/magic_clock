@echo off
cd /d "%~dp0"
python -m pytest tests/test_local_mock_data.py -v --tb=short
pause

"""Pytest configuration for the rbc (Rhythmbox control) package.

Adds the skill directory to sys.path so tests can import the ``rbc`` package
that lives alongside ``tests/``.
"""
import os
import sys

_SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SKILL_DIR not in sys.path:
    sys.path.insert(0, _SKILL_DIR)

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def pytest_configure(config):
    config.addinivalue_line("markers", "live: hits a running Rhythmbox (skipped when absent)")

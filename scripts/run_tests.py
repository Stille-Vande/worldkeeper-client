#!/usr/bin/env python3
"""Run client tests without repeating imported/inherited fixture suites."""
import importlib
import inspect
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'client')]
MODULES = (
    'hosting_client', 'client_plugins', 'client_access', 'client_admin', 'client_installer',
    'client_local_auth', 'client_local_modules', 'client_managed_database',
    'client_migration', 'client_nwsync', 'client_security', 'client_transfers',
    'client_updates', 'client_release', 'client_recovery_failures', 'client_packaging',
)
suite = unittest.TestSuite()
seen = set()
for name in MODULES:
    module = importlib.import_module('tests.' + name)
    for _, cls in inspect.getmembers(module, inspect.isclass):
        if cls.__module__ != module.__name__ or not issubclass(cls, unittest.TestCase):
            continue
        for method in unittest.defaultTestLoader.getTestCaseNames(cls):
            implementation = getattr(cls, method)
            if implementation in seen:
                continue
            seen.add(implementation)
            suite.addTest(cls(method))
result = unittest.TextTestRunner(verbosity=1).run(suite)
sys.exit(not result.wasSuccessful())

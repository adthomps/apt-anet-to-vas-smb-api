"""Loaded only by the stdio eval subprocess (PYTHONPATH points here).

Installs the eval netguard inside the MCP server process so a network attempt
there is blocked and written to ANET_EVAL_NETGUARD_LOG.
"""

import importlib.util
import os

_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "netguard.py")
_spec = importlib.util.spec_from_file_location("anet_eval_netguard", _path)
if _spec and _spec.loader:
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    _mod.install()

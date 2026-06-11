import sys
import importlib
from pathlib import Path

_root = str(Path(__file__).parent.parent)
sys.path.insert(0, _root)
_mod = importlib.import_module("mcp_servers")
if not hasattr(_mod, "mcp"):
    import importlib.util
    spec = importlib.util.spec_from_file_location("mcp_servers_top", Path(_root) / "mcp_servers.py")
    _mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(_mod)

mcp = _mod.mcp
ToolResult = _mod.ToolResult
import pytest


def test_portfolio_scan():
    result = mcp.call("portfolio", "scan_portfolio_stress", severity_threshold=3)
    assert isinstance(result, ToolResult)
    assert result.success is True
    assert "alerts" in result.data


def test_borrower_profile():
    result = mcp.call("portfolio", "get_borrower_profile", borrower_id="B0001")
    assert isinstance(result, ToolResult)


def test_dscr_history():
    result = mcp.call("portfolio", "get_dscr_history", borrower_id="B0001", n_quarters=8)
    assert isinstance(result, ToolResult)


def test_tool_result_has_latency():
    result = mcp.call("portfolio", "scan_portfolio_stress", severity_threshold=5)
    assert hasattr(result, "latency_ms")
    assert result.latency_ms >= 0

# coding: utf-8
"""MCP 客户端配置（--client claude/cursor/vscode）与版本号同步。"""
from __future__ import annotations

import json
import pathlib

import pytest

from minibt import __version__
from minibt.desk import mcp


def test_server_version_tracks_package_version():
    assert mcp.SERVER_VERSION == __version__


def test_config_payload_per_client():
    vscode = mcp.config_payload('vscode')
    entry = vscode['servers']['minibt-desk']
    assert entry['type'] == 'stdio'
    assert entry['args'][:2] == ['-m', 'minibt.desk.mcp']
    assert entry['env'] == {
        'MINIBT_DESK_MCP': '1', 'MINIBT_MCP_TOOLS': 'core'}
    assert 'mcpServers' not in vscode

    claude = mcp.config_payload('claude', 'all')
    entry2 = claude['mcpServers']['minibt-desk']
    assert entry2['env'] == {'MINIBT_DESK_MCP': '1'}
    assert 'type' not in entry2

    generic = mcp.config_payload()
    assert generic['mcpServers']['minibt-desk']['env'] == {
        'MINIBT_DESK_MCP': '1'}


def test_config_payload_custom_toolset_and_validation():
    payload = mcp.config_payload('cursor', 'core,desk_status')
    assert payload['mcpServers']['minibt-desk']['env'][
        'MINIBT_MCP_TOOLS'] == 'core,desk_status'
    with pytest.raises(ValueError):
        mcp.config_payload('unknown-client')


def test_client_config_paths():
    assert mcp.client_config_path('cursor').replace('\\', '/').endswith(
        '/.cursor/mcp.json')
    assert mcp.client_config_path('claude').endswith(
        'claude_desktop_config.json')
    assert mcp.client_config_path('vscode').replace('\\', '/').endswith(
        '/.vscode/mcp.json')


def test_write_config_merges_per_client_format(tmp_path):
    cursor_file = tmp_path / 'cursor-mcp.json'
    cursor_file.write_text(json.dumps({'mcpServers': {
        'other': {'command': 'x'}}}), encoding='utf-8')
    assert mcp.write_config(str(cursor_file), client='cursor') == str(
        cursor_file)
    data = json.loads(cursor_file.read_text(encoding='utf-8'))
    assert 'other' in data['mcpServers']
    assert data['mcpServers']['minibt-desk']['env'][
        'MINIBT_MCP_TOOLS'] == 'core'

    vscode_file = tmp_path / 'mcp.json'
    vscode_file.write_text(json.dumps({'servers': {
        'other': {'command': 'y'}}}), encoding='utf-8')
    mcp.write_config(str(vscode_file), client='vscode', toolset='all')
    vdata = json.loads(vscode_file.read_text(encoding='utf-8'))
    assert 'other' in vdata['servers']
    assert vdata['servers']['minibt-desk']['type'] == 'stdio'
    assert 'MINIBT_MCP_TOOLS' not in vdata['servers']['minibt-desk']['env']


def test_main_config_client_out(capsys, tmp_path):
    out = tmp_path / 'vscode-mcp.json'
    assert mcp.main(['--config', '--client', 'vscode', '--out',
                     str(out)]) == 0
    text = capsys.readouterr().out
    assert 'MCP 配置' in text and 'servers' in text
    data = json.loads(out.read_text(encoding='utf-8'))
    assert data['servers']['minibt-desk']['env'][
        'MINIBT_MCP_TOOLS'] == 'core'
    assert mcp.main(['--list', '--toolset', 'core']) == 0
    listed = json.loads(capsys.readouterr().out)
    assert 17 <= len(listed['tools']) < 77
    assert mcp.main(['--config', '--client', 'bogus']) == 2

import json
import sqlite3
from pathlib import Path
from anamnesis.service import AnamnesisService


def test_each_copilot_location_uses_its_own_policy(tmp_path: Path):
    home = tmp_path / 'home'
    for rel in ('.config/Code/User/workspaceStorage', 'Library/Application Support/Code/User/workspaceStorage'):
        p = home / rel / 'workspace' / 'state.vscdb'
        p.parent.mkdir(parents=True)
        with sqlite3.connect(p) as c:
            c.execute('create table ItemTable (key text, value text)')
            c.execute('insert into ItemTable values (?, ?)', ('chat.session', json.dumps({'messages': [{'role': 'user', 'content': 'portfolio context'}]})))
    service = AnamnesisService(workspace_root=tmp_path / 'index', home=home)
    found = [s for s in service.discover() if s.source_type == 'copilot_vscode' and s.file_count]
    assert len(found) == 2
    for source in found:
        service.authorize(source.source_id)
    result = service.index_authorized_sources()
    assert result.get('source_errors', 0) == 0, result
    assert result['documents'] == 2


def test_reauthorize_same_nondefault_location_does_not_invent_policy_change(tmp_path, monkeypatch):
    from anamnesis.cli import _prompt_authorize_with_policy_review
    home = tmp_path / 'home'
    p = home / 'Library/Application Support/Code/User/workspaceStorage/workspace/state.vscdb'
    p.parent.mkdir(parents=True)
    with sqlite3.connect(p) as c:
        c.execute('create table ItemTable (key text, value text)')
    service = AnamnesisService(workspace_root=tmp_path / 'index', home=home)
    source = next(s for s in service.discover() if s.source_type == 'copilot_vscode' and s.file_count)
    original = service.authorize(source.source_id)
    def unexpected_prompt(_):
        raise AssertionError('unchanged source should not request policy review')
    monkeypatch.setattr('builtins.input', unexpected_prompt)
    assert _prompt_authorize_with_policy_review(service, source.source_id, auto_approve=False) == original


def test_unknown_discovered_identity_is_still_refused(tmp_path, monkeypatch):
    from dataclasses import replace
    home = tmp_path / 'home'; p = home / '.config/Code/User/workspaceStorage/ws/state.vscdb'
    p.parent.mkdir(parents=True)
    with sqlite3.connect(p) as c:
        c.execute('create table ItemTable (key text, value text)')
        c.execute('insert into ItemTable values (?, ?)', ('chat.session', json.dumps({'messages': [{'role': 'user', 'content': 'context'}]})))
    service = AnamnesisService(workspace_root=tmp_path / 'index', home=home)
    found = service.discover(); source = next(s for s in found if s.source_type == 'copilot_vscode' and s.file_count)
    service.authorize(source.source_id)
    monkeypatch.setattr(service, 'discover', lambda: tuple(replace(s, definition_id='unrecognized') if s.source_id == source.source_id else s for s in found))
    result = service.index_authorized_sources()
    assert result['documents'] == 0
    assert result['source_errors'] == 1
    assert result['source_error_diagnostics'][0]['reason'].startswith('source_policy_drift:')

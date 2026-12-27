"""D6：声明式模块 SDK（manifest.ui → 面板 / 命令）✓"""
from __future__ import annotations

import hashlib
import json
import pathlib
import zipfile

from minibt.desk import module_sdk
from minibt.desk import packages as pkg
from minibt.desk import personal as personal
from minibt.desk.app import Desk

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK_TS = ROOT / 'jslib' / 'src' / 'desk'


def _make_zip(path, files, manifest):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            zf.writestr(name, content if isinstance(content, bytes)
                        else content.encode('utf-8'))
        zf.writestr('manifest.json',
                    json.dumps(manifest, ensure_ascii=False))


def _module_manifest(**extra):
    manifest = {
        'type': 'module',
        'name': 'demo-module',
        'version': '1.0.0',
        'description': '声明式模块示例',
        'ui': {
            'panels': [
                {'id': 'overview', 'label': '模块概览', 'title': '概览',
                 'format': 'markdown', 'file': 'overview.md'},
                {'id': 'metrics', 'label': '关键指标', 'format': 'kv',
                 'items': [{'key': 'API', 'value': 'v1'},
                           {'key': '作者', 'value': 'demo'}]},
                {'id': 'table', 'label': '数据表', 'format': 'table',
                 'columns': ['A', 'B'], 'rows': [['1', '2']]},
            ],
            'commands': [
                {'id': 'open-overview', 'label': '打开模块概览',
                 'action': 'open_panel', 'panel': 'overview'},
                {'id': 'say-hi', 'label': '模块提示',
                 'action': 'notify', 'message': 'Hello', 'level': 'success'},
                {'id': 'list-pkgs', 'label': '列出个人包',
                 'action': 'command', 'command': 'personal_package',
                 'payload': {'action': 'list'}},
            ],
        },
    }
    manifest.update(extra)
    return manifest


def _setup_personal(tmp_path, monkeypatch):
    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(personal, 'CONFIG_FILE',
                        str(tmp_path / 'personal' / 'config.json'))


def test_validate_ui_normalizes_and_rejects_unsafe(tmp_path, monkeypatch):
    _setup_personal(tmp_path, monkeypatch)
    files = {'overview.md': b'# Hello\n\nBody'}
    checked = module_sdk.validate_ui(_module_manifest()['ui'], files)
    assert checked['ok'] is True
    ui = checked['ui']
    assert [panel['id'] for panel in ui['panels']] == [
        'overview', 'metrics', 'table']
    assert ui['panels'][0]['content'].startswith('# Hello')
    assert ui['panels'][1]['items'][0] == {'key': 'API', 'value': 'v1'}
    assert ui['panels'][2]['rows'] == [['1', '2']]
    assert len(ui['commands']) == 3

    bad_cases = [
        {'panels': [{'id': 'bad id', 'label': 'x'}]},
        {'panels': [{'id': 'p1', 'label': 'x', 'format': 'html',
                     'content': '<script>'}]},
        {'panels': [{'id': 'p1', 'label': 'x', 'file': '../secret.md'}]},
        {'panels': [{'id': 'p1', 'label': 'x'},
                    {'id': 'p1', 'label': 'y'}]},
        {'commands': [{'id': 'c1', 'label': 'x', 'action': 'exec',
                       'command': 'bad'}]},
        {'commands': [{'id': 'c1', 'label': 'x', 'action': 'command',
                       'command': 'Bad Command'}]},
        {'commands': [{'id': 'c1', 'label': 'x', 'action': 'command',
                       'command': 'home', 'payload': {'x': list(range(5000))}}]},
        {'commands': [{'id': 'c1', 'label': 'x', 'action': 'open_panel',
                       'panel': 'missing'}]},
    ]
    for bad in bad_cases:
        result = module_sdk.validate_ui(bad, files)
        assert result['ok'] is False, bad


def test_form_show_if_condition_validation_and_normalization():
    checked = module_sdk.validate_ui({
        'panels': [{
            'id': 'form', 'label': '表单', 'format': 'form',
            'fields': [
                {'name': 'mode', 'label': '模式', 'type': 'select',
                 'options': ['basic', 'custom']},
                {'name': 'count', 'label': '数量', 'type': 'number',
                 'show_if': {'field': 'mode', 'equals': 'custom'}},
                {'name': 'note', 'label': '备注', 'type': 'text',
                 'required': True,
                 'show_if': {'field': 'mode', 'in': ['basic', 'custom']}},
                {'name': 'flag', 'label': '标志', 'type': 'checkbox',
                 'show_if': {'field': 'mode', 'not_equals': 'none'}},
                {'name': 'readonly_note', 'label': '只读', 'type': 'text',
                 'disabled_if': {'field': 'mode', 'equals': 'basic'}},
            ],
            'submit': {'id': 's', 'label': '提交', 'action': 'notify',
                       'message': 'ok'},
        }],
    })
    assert checked['ok'] is True
    fields = checked['ui']['panels'][0]['fields']
    assert fields[1]['show_if'] == {'field': 'mode', 'equals': 'custom'}
    assert fields[2]['show_if'] == {
        'field': 'mode', 'in': ['basic', 'custom']}
    assert fields[3]['show_if'] == {
        'field': 'mode', 'not_equals': 'none'}
    assert fields[4]['disabled_if'] == {
        'field': 'mode', 'equals': 'basic'}

    bad_disabled = module_sdk.validate_ui({
        'panels': [{
            'id': 'form', 'label': '表单', 'format': 'form',
            'fields': [
                {'name': 'mode', 'label': '模式', 'type': 'text'},
                {'name': 'note', 'label': '备注', 'type': 'text',
                 'disabled_if': {'field': 'missing', 'equals': 'x'}},
            ],
            'submit': {'id': 's', 'label': '提交', 'action': 'notify',
                       'message': 'ok'},
        }],
    })
    assert bad_disabled['ok'] is False

    remembered = module_sdk.validate_ui({
        'panels': [{
            'id': 'form', 'label': '表单', 'format': 'form',
            'remember': True,
            'fields': [
                {'name': 'code', 'label': '代码', 'type': 'text'},
            ],
            'submit': {'id': 's', 'label': '提交', 'action': 'notify',
                       'message': 'ok'},
        }],
    })
    assert remembered['ok'] is True
    assert remembered['ui']['panels'][0]['remember'] is True
    plain_form = module_sdk.validate_ui({
        'panels': [{
            'id': 'form', 'label': '表单', 'format': 'form',
            'fields': [
                {'name': 'code', 'label': '代码', 'type': 'text'},
            ],
            'submit': {'id': 's', 'label': '提交', 'action': 'notify',
                       'message': 'ok'},
        }],
    })
    assert plain_form['ui']['panels'][0]['remember'] is False

    bad_conditions = [
        'mode',
        {},
        {'field': 'missing', 'equals': 'x'},
        {'field': 'count', 'equals': 'x'},
        {'field': 'mode'},
        {'field': 'mode', 'equals': 'x', 'in': ['x']},
        {'field': 'mode', 'equals': ['x']},
        {'field': 'mode', 'in': []},
        {'field': 'mode', 'in': [['x']]},
        {'field': 'mode', 'in': list(range(25))},
        {'field': 'mode', 'equals': 'x', 'extra': 1},
    ]
    for condition in bad_conditions:
        result = module_sdk.validate_ui({
            'panels': [{
                'id': 'form', 'label': '表单', 'format': 'form',
                'fields': [
                    {'name': 'mode', 'label': '模式', 'type': 'text'},
                    {'name': 'count', 'label': '数量', 'type': 'number',
                     'show_if': condition},
                ],
                'submit': {'id': 's', 'label': '提交', 'action': 'notify',
                           'message': 'ok'},
            }],
        })
        assert result['ok'] is False, condition


def test_form_field_secret_and_remember_flags():
    checked = module_sdk.validate_ui({
        'panels': [{
            'id': 'form', 'label': '表单', 'format': 'form',
            'fields': [
                {'name': 'token', 'label': '令牌', 'type': 'text',
                 'secret': True},
                {'name': 'password', 'label': '密码', 'type': 'password'},
                {'name': 'temp', 'label': '临时', 'type': 'text',
                 'remember': False},
                {'name': 'plain', 'label': '普通', 'type': 'text'},
            ],
            'submit': {'id': 's', 'label': '提交', 'action': 'notify',
                       'message': 'ok'},
        }],
    })
    assert checked['ok'] is True
    fields = checked['ui']['panels'][0]['fields']
    assert fields[0].get('secret') is True
    assert fields[1].get('secret') is True
    assert fields[2].get('remember') is False
    assert 'secret' not in fields[3]
    assert 'remember' not in fields[3]


def test_form_required_if_and_help():
    checked = module_sdk.validate_ui({
        'panels': [{
            'id': 'form', 'label': '表单', 'format': 'form',
            'fields': [
                {'name': 'mode', 'label': '模式', 'type': 'text'},
                {'name': 'note', 'label': '备注', 'type': 'text',
                 'required_if': {'field': 'mode', 'equals': 'custom'},
                 'help': '模式为 custom 时必填'},
            ],
            'submit': {'id': 's', 'label': '提交', 'action': 'notify',
                       'message': 'ok'},
        }],
    })
    assert checked['ok'] is True
    fields = checked['ui']['panels'][0]['fields']
    assert fields[1]['required_if'] == {
        'field': 'mode', 'equals': 'custom'}
    assert fields[1]['help'] == '模式为 custom 时必填'

    bad = module_sdk.validate_ui({
        'panels': [{
            'id': 'form', 'label': '表单', 'format': 'form',
            'fields': [
                {'name': 'mode', 'label': '模式', 'type': 'text'},
                {'name': 'note', 'label': '备注', 'type': 'text',
                 'required_if': {'field': 'missing', 'equals': 'x'}},
            ],
            'submit': {'id': 's', 'label': '提交', 'action': 'notify',
                       'message': 'ok'},
        }],
    })
    assert bad['ok'] is False


def test_form_field_validation_constraints():
    checked = module_sdk.validate_ui({
        'panels': [{
            'id': 'form', 'label': '表单', 'format': 'form',
            'fields': [
                {'name': 'count', 'label': '数量', 'type': 'number',
                 'min': 1, 'max': 10},
                {'name': 'code', 'label': '代码', 'type': 'text',
                 'min_length': 2, 'max_length': 8, 'pattern': '^[A-Z]+$'},
                {'name': 'qty', 'label': '数量', 'type': 'number',
                 'step': 5, 'integer': True},
                {'name': 'base', 'label': '基准', 'type': 'number', 'min': 0},
                {'name': 'total', 'label': '总数', 'type': 'number',
                 'min_field': 'base', 'max_field': 'count'},
                {'name': 'lots', 'label': '手数', 'type': 'integer'},
            ],
            'submit': {'id': 's', 'label': '提交', 'action': 'notify',
                       'message': 'ok'},
        }],
    })
    assert checked['ok'] is True
    fields = checked['ui']['panels'][0]['fields']
    assert fields[0]['min'] == 1 and fields[0]['max'] == 10
    assert fields[1]['min_length'] == 2
    assert fields[1]['max_length'] == 8
    assert fields[1]['pattern'] == '^[A-Z]+$'
    assert fields[2]['step'] == 5 and fields[2]['integer'] is True
    assert fields[4]['min_field'] == 'base'
    assert fields[4]['max_field'] == 'count'
    assert fields[5]['type'] == 'number'
    assert fields[5]['integer'] is True

    bad_fields = [
        {'name': 'count', 'label': '数量', 'type': 'number', 'min': '1'},
        {'name': 'count', 'label': '数量', 'type': 'number', 'min': True},
        {'name': 'count', 'label': '数量', 'type': 'number',
         'min': 5, 'max': 1},
        {'name': 'code', 'label': '代码', 'type': 'text',
         'min_length': -1},
        {'name': 'code', 'label': '代码', 'type': 'text',
         'min_length': True},
        {'name': 'code', 'label': '代码', 'type': 'text',
         'min_length': 5, 'max_length': 2},
        {'name': 'code', 'label': '代码', 'type': 'text',
         'pattern': '['},
        {'name': 'code', 'label': '代码', 'type': 'text',
         'pattern': ['x']},
    ]
    for field in bad_fields:
        result = module_sdk.validate_ui({
            'panels': [{
                'id': 'form', 'label': '表单', 'format': 'form',
                'fields': [field],
                'submit': {'id': 's', 'label': '提交', 'action': 'notify',
                           'message': 'ok'},
            }],
        })
        assert result['ok'] is False, field

    bad_panels = [
        [{'name': 'qty', 'label': '数量', 'type': 'number', 'step': 0}],
        [{'name': 'qty', 'label': '数量', 'type': 'number', 'step': -1}],
        [{'name': 'qty', 'label': '数量', 'type': 'number', 'step': '5'}],
        [{'name': 'qty', 'label': '数量', 'type': 'number', 'step': True}],
        [{'name': 'total', 'label': '总数', 'type': 'number',
          'min_field': 'missing'}],
        [{'name': 'base', 'label': '基准', 'type': 'number'},
         {'name': 'total', 'label': '总数', 'type': 'number',
          'min_field': 'total'}],
        [{'name': 'base', 'label': '基准', 'type': 'text'},
         {'name': 'total', 'label': '总数', 'type': 'number',
          'min_field': 'base'}],
        [{'name': 'total', 'label': '总数', 'type': 'number',
          'max_field': 123}],
    ]
    for panel_fields in bad_panels:
        result = module_sdk.validate_ui({
            'panels': [{
                'id': 'form', 'label': '表单', 'format': 'form',
                'fields': panel_fields,
                'submit': {'id': 's', 'label': '提交', 'action': 'notify',
                           'message': 'ok'},
            }],
        })
        assert result['ok'] is False, panel_fields


def test_install_module_package_and_enable_disable(tmp_path, monkeypatch):
    _setup_personal(tmp_path, monkeypatch)
    root = str(tmp_path / 'pkgs')
    manifest = _module_manifest()
    zip_path = tmp_path / 'module.zip'
    _make_zip(zip_path, {'overview.md': '# Hello\n\n模块说明'},
              manifest)

    inspected = pkg.inspect_package(str(zip_path))
    assert inspected['ok'] is True
    assert inspected['package']['type'] == 'module'
    assert len(inspected['package']['ui']['panels']) == 3
    assert inspected['package']['ui']['panels'][0]['content'].startswith(
        '# Hello')

    installed = pkg.install_package(str(zip_path), root=root)
    assert installed['ok'] is True
    assert installed['package']['ui']['commands'][0]['id'] == 'open-overview'
    target = tmp_path / 'pkgs' / 'demo-module'
    assert (target / 'overview.md').is_file()
    assert (target / 'manifest.json').is_file()

    listed = module_sdk.list_modules(root=root)
    assert listed['ok'] is True and listed['total'] == 1
    module = listed['modules'][0]
    assert module['name'] == 'demo-module' and module['enabled'] is True
    assert len(module['panels']) == 3

    registry = module_sdk.module_registry(root=root)
    assert [panel['module'] for panel in registry['panels']] == [
        'demo-module'] * 3
    assert {cmd['id'] for cmd in registry['commands']} == {
        'open-overview', 'say-hi', 'list-pkgs'}

    disabled = pkg.disable_package('demo-module', root=root)
    assert disabled['ok'] is True
    assert module_sdk.module_registry(root=root)['panels'] == []
    assert module_sdk.module_registry(root=root)['commands'] == []
    assert module_sdk.list_modules(root=root)['modules'][0]['enabled'] is False

    enabled = pkg.enable_package('demo-module', root=root)
    assert enabled['ok'] is True
    assert len(module_sdk.module_registry(root=root)['panels']) == 3


def test_indicator_package_can_also_declare_ui(tmp_path, monkeypatch):
    _setup_personal(tmp_path, monkeypatch)
    root = str(tmp_path / 'pkgs')
    source = 'def my_indicator(frame, length=20):\n    return frame["close"]\n'
    manifest = {
        'type': 'indicator',
        'name': 'ind-ui',
        'version': '1.0.0',
        'entry': 'my_indicator.py',
        'files': {'my_indicator.py': hashlib.sha256(
            source.encode('utf-8')).hexdigest()},
        'ui': {'panels': [{'id': 'info', 'label': '说明',
                           'format': 'text', 'content': 'hello'}]},
    }
    zip_path = tmp_path / 'ind.zip'
    _make_zip(zip_path, {'my_indicator.py': source}, manifest)
    installed = pkg.install_package(str(zip_path), root=root)
    assert installed['ok'] is True
    registry = module_sdk.module_registry(root=root)
    assert registry['panels'][0]['module'] == 'ind-ui'


def test_module_package_rejects_bad_ui_and_export_keeps_ui(tmp_path,
                                                            monkeypatch):
    _setup_personal(tmp_path, monkeypatch)
    root = str(tmp_path / 'pkgs')
    manifest = _module_manifest()
    manifest['ui']['panels'][0]['file'] = '../escape.md'
    bad = tmp_path / 'bad.zip'
    _make_zip(bad, {'overview.md': 'x'}, manifest)
    result = pkg.install_package(str(bad), root=root)
    assert result['ok'] is False and 'manifest.ui' in result['error']

    good = tmp_path / 'good.zip'
    _make_zip(good, {'overview.md': '# ok'}, _module_manifest())
    assert pkg.install_package(str(good), root=root)['ok'] is True
    exported = pkg.export_package('demo-module',
                                  str(tmp_path / 'exported.zip'), root=root)
    assert exported['ok'] is True
    again = pkg.inspect_package(str(tmp_path / 'exported.zip'))
    assert again['ok'] is True
    assert len(again['package']['ui']['panels']) == 3


def test_desk_personal_package_pushes_module_sdk(tmp_path, monkeypatch):
    _setup_personal(tmp_path, monkeypatch)
    root = str(tmp_path / 'pkgs')
    zip_path = tmp_path / 'module.zip'
    _make_zip(zip_path, {'overview.md': '# Hello'}, _module_manifest())

    desk = Desk.__new__(Desk)
    desk.tabs = {}
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    desk._on_personal_menu = lambda payload=None: None
    desk._on_indicator_menu = lambda payload=None: None
    desk._on_personal_package({'action': 'install', 'path': str(zip_path),
                               'root': root})
    patches = [row for row in desk.pushed if row.get('type') == 'module_sdk']
    assert patches, '安装后应推送 module_sdk 补丁'
    latest = patches[-1]
    assert latest['ok'] is True
    assert latest['panels'][0]['id'] == 'overview'
    assert latest['commands'][0]['action'] == 'open_panel'
    assert latest['modules'][0]['name'] == 'demo-module'

    desk._on_personal_package({'action': 'disable', 'name': 'demo-module',
                               'root': root})
    latest = [row for row in desk.pushed
              if row.get('type') == 'module_sdk'][-1]
    assert latest['panels'] == [] and latest['commands'] == []


def test_actions_and_form_panels_validate():
    files = {'overview.md': b'# Hello'}
    ui = {
        'panels': [
            {'id': 'tools', 'label': '工具面板', 'format': 'text',
             'content': 'hello',
             'actions': [
                 {'id': 'refresh', 'label': '刷新', 'action': 'notify',
                  'message': 'done'},
                 {'label': '打开概览', 'action': 'open_panel',
                  'panel': 'overview'},
             ]},
            {'id': 'overview', 'label': '概览', 'format': 'markdown',
             'file': 'overview.md'},
            {'id': 'search', 'label': '查询', 'format': 'form',
             'fields': [
                 {'name': 'code', 'label': '代码', 'type': 'text',
                  'required': True},
                 {'name': 'limit', 'label': '条数', 'type': 'number',
                  'default': 20},
                 {'name': 'mode', 'label': '模式', 'type': 'select',
                  'options': [{'value': 'a', 'label': 'A'}, 'b']},
                 {'name': 'all', 'label': '全部', 'type': 'checkbox'},
             ],
             'submit': {'label': '查询', 'action': 'command',
                        'command': 'personal_package',
                        'payload': {'action': 'list'}}},
        ],
    }
    checked = module_sdk.validate_ui(ui, files)
    assert checked['ok'] is True
    panels = checked['ui']['panels']
    assert panels[0]['actions'][0]['action'] == 'notify'
    assert panels[0]['actions'][0]['id'] == 'refresh'
    assert panels[0]['actions'][1]['id'].endswith('-act1')
    form = panels[2]
    assert form['format'] == 'form'
    assert [field['name'] for field in form['fields']] == [
        'code', 'limit', 'mode', 'all']
    assert form['submit']['command'] == 'personal_package'
    assert panels[0]['actions']

    bad_cases = [
        {'panels': [{'id': 'p', 'label': 'P', 'format': 'form',
                     'fields': [{'name': 'x', 'type': 'bad'}],
                     'submit': {'action': 'notify', 'message': 'x'}}]},
        {'panels': [{'id': 'p', 'label': 'P', 'format': 'form',
                     'fields': [{'name': 'x'}],
                     'submit': {'action': 'command',
                                'command': 'bad command'}}]},
        {'panels': [{'id': 'p', 'label': 'P', 'actions': [
            {'label': 'x', 'action': 'notify', 'message': 'x'}
        ] * 12}]},
        {'panels': [{'id': 'p', 'label': 'P',
                     'actions': [{'id': 'a', 'label': 'x',
                                  'action': 'open_panel',
                                  'panel': 'missing'}]}]},
    ]
    for bad in bad_cases:
        result = module_sdk.validate_ui(bad, files)
        assert result['ok'] is False, bad


def test_module_hot_reload_and_all_modules(tmp_path, monkeypatch):
    _setup_personal(tmp_path, monkeypatch)
    root = str(tmp_path / 'pkgs')
    manifest = _module_manifest()
    zip_path = tmp_path / 'module.zip'
    _make_zip(zip_path, {'overview.md': '# Hello'}, manifest)
    assert pkg.install_package(str(zip_path), root=root)['ok'] is True

    payload = module_sdk.module_sdk_payload(root=root)
    assert len(payload['all_modules']) == 1
    assert len(payload['panels']) == 3

    # 修改磁盘 manifest → 刷新后热重载（不需要重新安装）✓
    target = tmp_path / 'pkgs' / 'demo-module'
    changed = dict(manifest)
    changed['ui'] = dict(manifest['ui'])
    changed['ui']['panels'] = list(manifest['ui']['panels']) + [
        {'id': 'extra', 'label': '热重载面板', 'format': 'text',
         'content': 'hot'},
    ]
    (target / 'manifest.json').write_text(
        json.dumps(changed, ensure_ascii=False), encoding='utf-8')
    fresh = module_sdk.module_sdk_payload(root=root)
    assert [panel['id'] for panel in fresh['panels']] == [
        'overview', 'metrics', 'table', 'extra']
    assert len(fresh['all_modules'][0]['panels']) == 4


def test_desk_reload_package_pushes_module_sdk(tmp_path, monkeypatch):
    _setup_personal(tmp_path, monkeypatch)
    root = str(tmp_path / 'pkgs')
    zip_path = tmp_path / 'module.zip'
    _make_zip(zip_path, {'overview.md': '# Hello'}, _module_manifest())
    desk = Desk.__new__(Desk)
    desk.tabs = {}
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    desk._on_personal_menu = lambda payload=None: None
    desk._on_indicator_menu = lambda payload=None: None
    desk._on_personal_package({'action': 'install', 'path': str(zip_path),
                               'root': root})
    desk.pushed.clear()
    desk._on_personal_package({'action': 'reload', 'name': 'demo-module',
                               'root': root})
    patches = [row for row in desk.pushed if row.get('type') == 'module_sdk']
    assert patches and patches[-1]['all_modules'][0]['name'] == 'demo-module'


def test_frontend_module_sdk_wiring():
    app = (DESK_TS / 'app.ts').read_text(encoding='utf-8')
    panel = (DESK_TS / 'module-panel.ts').read_text(encoding='utf-8')
    assert "case 'module_sdk':" in app
    assert 'private _applyModuleSdk(' in app
    assert 'private _runModuleCommand(' in app
    assert 'private _openModulePanel(' in app
    assert 'private _openModulePanelTab(' in app
    assert 'private _openModuleManager(' in app
    assert 'private _renderModuleManager(' in app
    assert '模块管理' in app
    assert 'private readonly modulePanelPages' in app
    assert 'private readonly modulePendingResults' in app
    assert "kind: 'module'" in app
    assert '模块面板：' in app
    assert "action === 'open_panel'" in app
    assert "action === 'command'" in app
    assert 'requires_confirm' in app
    assert 'showResult(' in app
    assert 'source_panel' in app
    assert 'onOpenModuleManager' in app
    assert 'desk-module-overlay' in app
    assert 'export function renderMarkdown(' in panel
    assert 'export function buildModulePanelBody(' in panel
    assert 'export class ModulePanelPage' in panel
    assert 'desk-module-table' in panel
    assert 'desk-module-form' in panel
    assert 'data-module-field' in panel
    assert 'desk-module-link' in panel
    assert 'from_form: true' in panel
    assert 'requires_confirm' in panel
    assert 'showResult(' in panel
    suite_ts = (DESK_TS / 'suite-pages.ts').read_text(encoding='utf-8')
    assert 'onOpenModuleManager' in suite_ts
    assert 'renderModules(' in suite_ts
    assert 'op-module-list' in suite_ts
    assert 'load_error' in suite_ts
    css = (DESK_TS / 'desk.css').read_text(encoding='utf-8')
    assert '.desk-module-panel {' in css
    assert '.desk-module-table {' in css
    assert '.desk-module-result {' in css
    assert '.desk-module-manager-error {' in css
    assert '.desk-module-page {' in css
    assert '.desk-module-form {' in css
    assert '.desk-module-manager {' in css


def test_permissions_side_effects_and_command_whitelist():
    files = {'overview.md': b'# Hello'}
    ui = {
        'panels': [
            {'id': 'overview', 'label': '概览', 'format': 'markdown',
             'file': 'overview.md'},
            {'id': 'form', 'label': '表单', 'format': 'form',
             'fields': [{'name': 'code'}],
             'submit': {'label': '打开', 'action': 'command',
                        'command': 'chart_open', 'payload': {}}},
        ],
        'commands': [
            {'id': 'safe', 'label': '安全命令', 'action': 'command',
             'command': 'personal_package', 'payload': {'action': 'list'}},
            {'id': 'risky', 'label': '风险命令', 'action': 'command',
             'command': 'chart_open', 'payload': {}},
        ],
    }
    # 非白名单命令需要显式 permissions 声明
    rejected = module_sdk.validate_ui(ui, files)
    assert rejected['ok'] is False
    assert 'permissions' in rejected['error']
    checked = module_sdk.validate_ui(
        ui, files, permissions=['ui', 'notify', 'command'],
        side_effects=['command'])
    assert checked['ok'] is True
    normalized = checked['ui']
    assert normalized['permissions'] == ['ui', 'notify', 'command']
    assert normalized['sideEffects'] == ['command']
    commands = {item['id']: item for item in normalized['commands']}
    assert commands['safe'].get('requires_confirm') is None
    assert commands['risky']['requires_confirm'] is True
    assert normalized['panels'][1]['submit']['requires_confirm'] is True
    # 未知权限 / 缺少副作用声明 → 拒绝
    assert module_sdk.validate_ui(
        ui, files, permissions=['ui', 'unknown'],
        side_effects=['command'])['ok'] is False
    missing = module_sdk.validate_ui(
        ui, files, permissions=['ui', 'notify', 'command'],
        side_effects=['notify'])
    assert missing['ok'] is False and 'sideEffects' in missing['error']
    # notify 动作缺少 notify 权限 → 拒绝
    notify_only = {'commands': [
        {'id': 'n', 'label': '提示', 'action': 'notify', 'message': 'x'}]}
    assert module_sdk.validate_ui(
        notify_only, permissions=['ui'], side_effects=['notify'])['ok'] is False


def test_module_list_reports_source_hash_and_load_error(tmp_path,
                                                       monkeypatch):
    _setup_personal(tmp_path, monkeypatch)
    root = str(tmp_path / 'pkgs')
    manifest = _module_manifest(
        permissions=['ui', 'notify', 'command'],
        sideEffects=['notify', 'command'])
    zip_path = tmp_path / 'module.zip'
    _make_zip(zip_path, {'overview.md': '# Hello'}, manifest)
    installed = pkg.install_package(str(zip_path), root=root)
    assert installed['ok'] is True
    listed = module_sdk.list_modules(root=root)
    module = listed['modules'][0]
    assert module['path'].endswith('demo-module')
    assert module['source'] in ('installed', 'directory')
    assert module['sha256'] == installed['package']['sha256']
    assert module['permissions'] == ['ui', 'notify', 'command']
    assert module['sideEffects'] == ['notify', 'command']
    assert module['load_error'] == ''
    # 磁盘 manifest 损坏 → 报告加载错误，但回退安装记录里的 ui 仍可用
    target = tmp_path / 'pkgs' / 'demo-module'
    (target / 'manifest.json').write_text('{bad json', encoding='utf-8')
    broken = module_sdk.list_modules(root=root)['modules'][0]
    assert 'manifest.json' in broken['load_error']
    assert len(broken['panels']) == 3

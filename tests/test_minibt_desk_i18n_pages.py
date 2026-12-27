"""Phase 9：中英双语收口（后端消息结构化 + 前端统一渲染 + 词典产物）✓

* 后端 `minibt/desk/i18n.py`：`t(template, **params)` 归一占位符并生成
  `template + params + text`；`protocol` 的 toast / status / alert / login
  补丁携带可选 `i18nKey + params`（向后兼容旧字段）✓
* 前端 `phase9-dict.ts` / `desk-phase9-en.js`：后端界面消息英文词典（懒加载）✓
* `app.ts` 统一渲染 toast / status / alert / login / rows_loading ✓
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(*parts: str) -> str:
    return ROOT.joinpath(*parts).read_text(encoding='utf-8')


def test_backend_i18n_t_normalizes_placeholders_and_renders_chinese():
    from minibt.desk.i18n import LocalizedText, t, apply_fields

    msg = t('已保存布局：{name}（{count} 个）', name='我的主图', count=3)
    assert isinstance(msg, LocalizedText)
    assert msg.template == '已保存布局：{v1}（{v2} 个）'
    assert msg.params == {'v1': '我的主图', 'v2': '3'}
    assert msg.text == '已保存布局：我的主图（3 个）'
    assert str(msg) == msg.text

    patch: dict = {'type': 'toast'}
    apply_fields(patch, 'text', value=msg)
    assert patch['text'] == '已保存布局：我的主图（3 个）'
    assert patch['i18nKey'] == '已保存布局：{v1}（{v2} 个）'
    assert patch['params'] == {'v1': '我的主图', 'v2': '3'}

    # 旧调用（纯字符串）保持原样，不带结构化字段 ✓
    legacy: dict = {'type': 'toast'}
    apply_fields(legacy, 'text', value='交易未启用')
    assert legacy == {'type': 'toast', 'text': '交易未启用'}


def test_protocol_patches_carry_optional_i18n_fields_and_backward_compatible():
    from minibt.desk import protocol as p
    from minibt.desk.i18n import t

    # 旧调用：字段 / 类型不变 ✓
    old = p.patch_toast('已导出 1 行（CSV）：/tmp/q.csv', 'success')
    assert old['type'] == 'toast' and old['level'] == 'success'
    assert 'i18nKey' not in old

    # 新调用：LocalizedText → i18nKey + params + text ✓
    new = p.patch_toast(t('下单失败：{text}', text='timeout'), 'error')
    assert new['text'] == '下单失败：timeout'
    assert new['i18nKey'] == '下单失败：{v1}'
    assert new['params'] == {'v1': 'timeout'}

    login = p.patch_login('futures', 'error', ok=False,
                          text=t('天勤登录失败：{error}', error='超时'))
    assert login['text'] == '天勤登录失败：超时'
    assert login['i18nKey'] == '天勤登录失败：{v1}'
    assert login['params'] == {'v1': '超时'}
    assert login['ok'] is False

    status = p.patch_status(t('{kind} 重连失败：{error}',
                              kind='futures', error='掉线'))
    assert status['i18nKey'] == '{v1} 重连失败：{v2}'
    assert status['params'] == {'v1': 'futures', 'v2': '掉线'}

    alert = p.patch_alert(t('提示'), t('风控拒单：{reason}', reason='连续拒单'),
                          detail='风控', level='error')
    assert alert['type'] == 'alert'
    assert alert['title'] == '提示'
    assert alert['titleI18nKey'] == '提示'
    assert alert['message'] == '风控拒单：连续拒单'
    assert alert['i18nKey'] == '风控拒单：{v1}'
    assert alert['params'] == {'v1': '连续拒单'}
    assert alert['detail'] == '风控'


def test_key_flows_use_localized_templates_in_backend_source():
    trading = _read('minibt', 'desk', 'trading.py')
    assert "t('风控拒单：{reason}', reason=reason)" in trading
    assert "t('下单失败：{text}', text=text)" in trading
    assert '改单的新单被拒（{reason}）' in trading
    risk = _read('minibt', 'desk', 'risk.py')
    assert "t('交易风控熔断：{reason}。处理完问题后执行 `risk_reset` 解除。'" in risk
    assert '连续拒单 {count} 次（阈值 {limit}）' in risk
    login = _read('minibt', 'desk', 'commands_login.py')
    assert '天勤登录失败：{error}' in login
    assert "t('{kind} 重连失败：{error}'" in login
    assert '实盘账户缺少：{missing}' in login
    alert = _read('minibt', 'desk', 'commands_alert.py')
    assert '_protocol.patch_alert(title, message, detail, level)' in alert


def test_phase9_dictionary_and_frontend_rendering_wired():
    dictionary = _read('jslib', 'src', 'desk', 'i18n', 'phase9-dict.ts')
    assert 'export const PHASE9_EN' in dictionary
    for key in ['下单失败：{v1}', '风控拒单：{v1}',
                '交易风控熔断：{v1}。处理完问题后执行 `risk_reset` 解除。',
                '交易风控熔断：{v1}（risk_reset 解除）',
                '天勤登录失败：{v1}', '{v1} 重连失败：{v2}', '交易日历已更新']:
        assert f"'{key}'" in dictionary

    app = _read('jslib', 'src', 'desk', 'app.ts')
    assert "from './i18n/backend-i18n'" in app
    assert 'backendText(' in app and 'backendTitle(' in app
    assert 'private serverStatusPatch' in app
    assert "case 'toast'" in app and "case 'alert'" in app
    assert 'setChartStatusFromServer' in app
    assert '_applyLanguageChange' in app
    assert 'ensurePhase9EnDict()' in app

    loader = _read('jslib', 'src', 'desk', 'phase9-en-loader.ts')
    assert "'desk-phase9-en.js'" in loader and "'DeskPhase9En'" in loader
    bundle = _read('jslib', 'src', 'desk', 'phase9-en-bundle.ts')
    assert 'registerUiEnBundle(PHASE9_EN)' in bundle
    index = _read('jslib', 'src', 'desk', 'index.ts')
    assert 'ensurePhase9EnDict()' in index
    ui_i18n = _read('jslib', 'src', 'desk', 'ui-i18n.ts')
    assert 'translateTemplateAt(core, depth + 1)' in ui_i18n
    backend = _read('jslib', 'src', 'desk', 'i18n', 'backend-i18n.ts')
    assert 'backendText' in backend and 'backendTitle' in backend


def test_phase9_bundle_artifacts_present_in_dist_and_site_js():
    for rel in [('jslib', 'dist', 'desk-phase9-en.js'),
                ('pylightcharts', 'js', 'desk-phase9-en.js')]:
        path = ROOT.joinpath(*rel)
        assert path.exists(), path
        text = path.read_text(encoding='utf-8')
        assert 'DeskPhase9En' in text
        assert len(text) > 5000


def test_settings_nav_and_language_switch_use_catalogs():
    settings = _read('jslib', 'src', 'desk', 'settings-page.ts')
    assert "t('app.language')" in settings
    assert 'app_lang' in settings
    language = _read('jslib', 'src', 'desk', 'app-language.ts')
    assert 'desk:language-changed' in language
    app = _read('jslib', 'src', 'desk', 'app.ts')
    assert "if (key === 'app_lang')" in app
    assert '_applyLanguageChange' in app
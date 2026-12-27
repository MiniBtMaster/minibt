# coding: utf-8
"""#10 本地准备：60s Demo 分镜 / 字幕 + Crypto / US Stocks / CSV 5 分钟教程。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'minibt' / 'docs'


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_storyboard_json_and_generated_artifacts():
    shot_file = DOCS / 'demo' / '60s-shotlist.json'
    data = json.loads(shot_file.read_text(encoding='utf-8'))
    assert 60 <= data['duration_sec'] <= 90
    shots = data['shots']
    assert len(shots) >= 5
    # 顺序、时长、字幕齐全
    last = 0
    for shot in shots:
        assert shot['end'] > shot['start']
        assert shot['start'] >= last - 1e-6
        assert shot['caption'].strip() and shot['action'].strip()
        last = shot['end']
    assert abs(last - data['duration_sec']) < 1e-6
    script = _load('_build_demo_storyboard',
                   ROOT / 'minibt' / 'scripts' / 'build_demo_storyboard.py')
    assert script.validate_storyboard(data) == []
    assert script.main(['--check']) == 0
    srt = (DOCS / 'assets' / 'desk-demo-60s.en.srt').read_text(
        encoding='utf-8')
    assert '00:00:00,000 --> 00:00:08,000' in srt
    assert 'minibt desk' in srt
    assert srt.count('-->') == len(shots)
    md = (DOCS / 'demo' / '60s-shotlist.md').read_text(encoding='utf-8')
    assert '60s-shotlist' in md or 'offline demo' in md
    assert 'make_demo_video.py' in md
    assert 'desk-demo-60s.en.srt' in md
    assert 'manual' in md.lower()


def test_docs_demo_and_three_tutorials_have_required_sections():
    demo = (DOCS / 'en' / 'demo-60s.md').read_text(encoding='utf-8')
    for token in ('75', 'Storyboard', 'Recording checklist', 'synthetic',
                  'desk-demo-60s.en.srt', 'make_demo_video.py', 'manual'):
        assert token in demo, token
    tutorials = {
        'tutorial-crypto.md': ('read-only', 'Binance', 'Bybit', 'OKX',
                               'sample_btc_daily.csv', 'Storyboard',
                               'Captions', 'not financial advice'),
        'tutorial-us-stocks.md': ('Futu OpenD', 'America/New_York',
                                  'sample_spy_daily.csv', 'Storyboard',
                                  'Captions', 'not financial advice'),
        'tutorial-csv-desk.md': ('datetime,open,high,low,close,volume',
                                 'minibt desk --offline', 'Share report',
                                 'Storyboard', 'Captions',
                                 'not financial advice'),
    }
    for name, tokens in tutorials.items():
        text = (DOCS / 'en' / name).read_text(encoding='utf-8')
        for token in tokens:
            assert token in text, (name, token)
        # 5 分钟分镜 5 段左右
        assert text.count('| 0:') + text.count('| 1:') + text.count('| 2:') \
            + text.count('| 3:') + text.count('| 4:') >= 4
        assert 'Recording checklist' in text
        assert 'DATA_SOURCES.md' in text


def test_storyboard_validation_rejects_bad_data(tmp_path):
    script = _load('_build_demo_storyboard2',
                   ROOT / 'minibt' / 'scripts' / 'build_demo_storyboard.py')
    bad = {
        'duration_sec': 75,
        'shots': [
            {'start': 0, 'end': 10, 'caption': 'a', 'action': 'x'},
            {'start': 5, 'end': 20, 'caption': 'b', 'action': 'y'},
        ],
    }
    errors = script.validate_storyboard(bad)
    assert any('overlaps' in item for item in errors)
    assert any('duration_sec' in item for item in errors)
    assert '--> 00:00:12,500' in script.build_srt({
        'shots': [{'start': 10, 'end': 12.5, 'caption': 'hi'}]})

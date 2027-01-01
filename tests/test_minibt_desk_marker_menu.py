"""画图工具栏「添加标记」菜单 + 文本/笔记类注解。

背景：lightweight-charts 原生 series markers 只支持 K 线上的
arrowUp / arrowDown / circle / square 与固定 3 个位置；其余注解统一走
DOM 覆盖层，和现有 emoji / 贴纸图标同一套坐标系与持久化。
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding='utf-8')


def test_both_chart_pages_open_marker_menu_instead_of_dialog():
    for name in ('chart-page.ts', 'local-chart-page.ts'):
        source = _read(f'jslib/src/desk/{name}')
        assert 'openMarkerDialog(button' not in source
        assert 'this._openMarkerToolsMenu(this.activeCell, anchor)' in source
        # 2027-01-02：K 线信息「更多」菜单里的「添加标记」入口删除
        # （左侧栏画线工具已有该入口，避免重复）✓
        assert "label: '添加标记'" not in source
        assert 'this._openMarkerToolsMenu(index, anchor)' not in source
        assert 'openMarkerMenu(anchor, {' in source
        assert "onKlineMarker: () => openMarkerDialog(anchor" in source
        assert 'onAnnotation: (pick) => {' in source


def test_marker_menu_entries_and_note_types():
    source = _read('jslib/src/desk/chart-annotations.ts')
    assert "label: 'K线图标记'" in source
    assert "{label: '文本和笔记', heading: true}" in source
    assert "{label: '内容', heading: true}" in source
    for label in ('文字', '笔记', '价格笔记', '置顶', '表格', '标注',
                  '评论', '价格标签', '指示牌', '旗标', '图片'):
        assert f"label: '{label}'" in source
    # 未实现 / 社交类不放入菜单
    assert "label: '帖子'" not in source
    assert "label: '观点'" not in source


def test_chart_view_persists_annotation_fields():
    source = _read('jslib/src/desk/chart-view.ts')
    assert 'noteType?: MarkerNoteType;' in source
    assert 'image?: string;' in source
    assert 'table?: string[][];' in source
    assert "noteTypes.includes(noteType as MarkerNoteType)" in source
    assert "typeof row.image === 'string' && row.image" in source
    assert "const table = Array.isArray(row.table)" in source
    # K线图标记对话框文案说明固定 3 个位置（弹窗已拆到 chart-view-dialog.ts ✓）
    dialog = _read('jslib/src/desk/chart-view-dialog.ts')
    assert 'K 线图标记位置固定为 3 种' in dialog


def test_annotation_layer_rendering_and_css():
    view = _read('jslib/src/desk/chart-annotations.ts')
    assert 'createAnnotationNode' in view
    assert 'desk-note-table' in view
    assert 'desk-note-image' in view
    assert "bindTextEdit(text" in view
    for name in ('chart-page.ts', 'local-chart-page.ts'):
        source = (_read(f'jslib/src/desk/{name}')
                  + _read('jslib/src/desk/chart-page-shared.ts'))
        assert 'if (record.noteType) {' in source
        assert 'createAnnotationNode(record, {' in source
        assert 'private _bindAnnotationNode(' in source
        assert 'records.filter((record) => !record.noteType).map' in source
    css = (_read('jslib/src/desk/desk.css') + _read('jslib/src/desk/desk-pages.css'))
    assert '.desk-menu-heading {' in css
    assert '.desk-note {' in css
    assert '.desk-note-table td {' in css
    assert '.desk-note-image {' in css
    built = '\n'.join(
        path.read_text(encoding='utf-8', errors='ignore')
        for path in (ROOT / 'pylightcharts' / 'js').glob('desk*.js'))
    assert 'K线图标记' in built
    assert '文本和笔记' in built
    assert 'desk-note' in built


def test_image_annotation_is_selectable_draggable_resizable():
    """图片注解必须可点选 / 拖动 / 四角缩放 / 右键菜单 ✓"""
    for name in ('chart-page.ts', 'local-chart-page.ts'):
        source = _read(f'jslib/src/desk/{name}')
        assert 'private _annotationResizeBox(' in source
        assert 'private _startAnnotationResize(' in source
        assert "record.noteType === 'image'" in source
        assert 'this._annotationResizeBox(cell, record, el)' in source
        assert "items.push({label: '重置大小'" in source
    view = _read('jslib/src/desk/chart-annotations.ts')
    assert 'export const IMAGE_BASE_WIDTH = 180;' in view
    assert 'root.style.width = `${Math.round(IMAGE_BASE_WIDTH * scale)}px`;' in view
    css = (_read('jslib/src/desk/desk.css') + _read('jslib/src/desk/desk-pages.css'))
    image_block = css.split('.desk-note-image {', 1)[1].split('}', 1)[0]
    assert 'pointer-events: auto;' in image_block
    assert 'width: 100%;' in image_block
    assert '.desk-note-image-wrap.selected {' in css


def test_image_note_has_no_filename_caption_and_icons_above_notes():
    view = _read('jslib/src/desk/chart-annotations.ts')
    image_branch = view.split("if (type === 'image') {", 1)[1]         .split("root.classList.add('desk-note-card');", 1)[0]
    assert 'caption' not in image_branch
    assert 'bindTextEdit' not in image_branch
    assert "text: ''," in view
    assert "if (type === 'image') return meta.label;" in view
    css = (_read('jslib/src/desk/desk.css') + _read('jslib/src/desk/desk-pages.css'))
    assert '.desk-user-marker-icon { z-index: 4; }' in css
    assert '.desk-user-marker-icon.selected { z-index: 7; }' in css

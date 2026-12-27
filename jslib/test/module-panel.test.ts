/** D6：声明式模块面板（安全 Markdown / 表单 / 动作 / 独立页签）✓ */
import { describe, expect, it } from 'vitest';
import { installDom } from './dom';

describe('module panel renderer', () => {
    it('renders safe markdown (no HTML injection)', async () => {
        const stub = installDom();
        const { renderMarkdown } = await import('../src/desk/module-panel');
        const root = renderMarkdown([
            '# Title',
            '',
            '**bold** `code` [link](https://example.com)',
            '[bad](javascript:alert(1))',
            '',
            '- item1',
            '- item2',
            '',
            '```js',
            '<script>alert(1)</script>',
            '```',
        ].join('\n'));
        const heading = root.querySelector('.desk-module-heading');
        expect(heading?.textContent).toBe('Title');
        expect(root.textContent).toContain('bold');
        expect(root.textContent).toContain('code');
        const link = root.querySelector('.desk-module-link');
        expect(link?.textContent).toBe('link');
        expect(link).toBeTruthy();
        expect(link!.innerHTML).toBe('');
        expect(root.textContent).toContain('javascript:alert(1)');
        expect(root.textContent).toContain('<script>alert(1)</script>');
        expect(root.querySelectorAll('.desk-module-list').length).toBe(1);
        void stub;
    });

    it('form collects fields and merges submit payload', async () => {
        const stub = installDom();
        const { buildModulePanelBody } = await import('../src/desk/module-panel');
        const actions: any[] = [];
        const body = buildModulePanelBody({
            id: 'form',
            label: '查询',
            format: 'form',
            fields: [
                { name: 'code', label: '代码', type: 'text', default: 'rb' },
                { name: 'limit', label: '条数', type: 'number', default: 10 },
                { name: 'all', label: '全部', type: 'checkbox' },
                { name: 'mode', label: '模式', type: 'select',
                  options: [{ value: 'a', label: 'A' }, { value: 'b', label: 'B' }] },
            ],
            submit: {
                id: 's', label: '查询', action: 'command',
                command: 'personal_package', payload: { action: 'list' },
            },
        }, (action) => actions.push(action));
        const inputs = body.querySelectorAll('.desk-module-form-input');
        expect(inputs.length).toBe(4);
        inputs[0].value = 'ag2610';
        inputs[1].value = '50';
        inputs[2].checked = true;
        inputs[3].value = 'b';
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(1);
        expect(actions[0].action).toBe('command');
        expect(actions[0].command).toBe('personal_package');
        expect(actions[0].payload).toEqual({
            action: 'list', code: 'ag2610', limit: 50, all: true, mode: 'b',
        });
        void stub;
    });

    it('module panel page supports tab lifecycle and actions', async () => {
        const stub = installDom();
        const { ModulePanelPage } = await import('../src/desk/module-panel');
        const actions: any[] = [];
        const page = new ModulePanelPage({
            theme: 'dark',
            panel: {
                id: 'overview', label: '概览', module: 'demo',
                format: 'markdown', content: '# Hello',
                actions: [{ id: 'a1', label: '动作', action: 'notify',
                            message: 'hi' }],
            },
            onAction: (action) => actions.push(action),
        });
        expect(page.element.querySelector('.desk-module-heading')?.textContent)
            .toBe('Hello');
        page.element.querySelector('.desk-module-action')!.click();
        expect(actions[0].message).toBe('hi');
        expect(actions[0].module).toBe('demo');
        page.setSpec({
            id: 'overview', label: '概览', module: 'demo',
            format: 'kv', items: [{ key: 'A', value: 'B' }],
        });
        expect(page.element.querySelector('.desk-module-kv-row')).toBeTruthy();
        page.hide();
        expect(page.element.style.display).toBe('none');
        page.show();
        expect(page.element.style.display).toBe('');
        page.showResult('已提交', 'success');
        expect(page.element.querySelector('.desk-module-result')?.textContent)
            .toBe('已提交');
        page.clearResult();
        expect(page.element.querySelector('.desk-module-result')).toBeNull();
        page.destroy();
        void stub;
    });

    it('form show_if hides fields and skips hidden required/payload', async () => {
        const stub = installDom();
        const { buildModulePanelBody } = await import('../src/desk/module-panel');
        const actions: any[] = [];
        const body = buildModulePanelBody({
            id: 'form', label: '配置', format: 'form',
            fields: [
                { name: 'mode', label: '模式', type: 'select',
                  default: 'basic', options: [
                      { value: 'basic', label: '基础' },
                      { value: 'custom', label: '自定义' }] },
                { name: 'limit', label: '数量', type: 'number', default: 5,
                  show_if: { field: 'mode', equals: 'custom' } },
                { name: 'note', label: '备注', type: 'text', required: true,
                  show_if: { field: 'mode', not_equals: 'basic' } },
                { name: 'flag', label: '启用', type: 'checkbox',
                  show_if: { field: 'mode', in: ['basic', 'custom'] } },
            ],
            submit: { id: 's', label: '提交', action: 'command',
                      command: 'personal_package' },
        }, (action) => actions.push(action));
        const rows = body.querySelectorAll('.desk-module-form-row');
        expect(rows.length).toBe(4);
        expect(rows[1].style.display).toBe('none');
        expect(rows[2].style.display).toBe('none');
        expect(rows[3].style.display).toBe('');
        // 隐藏字段不参与必填校验，也不进入 payload
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(1);
        expect(actions[0].payload).toEqual({ mode: 'basic', flag: false });
        // 切到 custom → 数量 / 备注显示；备注必填开始生效
        const inputs = body.querySelectorAll('.desk-module-form-input');
        inputs[0].value = 'custom';
        inputs[0].dispatch('change');
        expect(rows[1].style.display).toBe('');
        expect(rows[2].style.display).toBe('');
        expect(rows[3].style.display).toBe('');
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(1);
        expect(body.querySelector('.desk-module-form-error')?.textContent)
            .toContain('备注');
        inputs[2].value = 'hello';
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(2);
        expect(actions[1].payload).toEqual({
            mode: 'custom', limit: 5, note: 'hello', flag: false,
        });
        void stub;
    });

    it('form disabled_if disables inputs and skips disabled from payload', async () => {
        const stub = installDom();
        const { buildModulePanelBody } = await import('../src/desk/module-panel');
        const actions: any[] = [];
        const body = buildModulePanelBody({
            id: 'form', label: '配置', format: 'form',
            fields: [
                { name: 'lock', label: '锁定', type: 'checkbox',
                  default: true },
                { name: 'code', label: '代码', type: 'text', default: 'rb',
                  required: true,
                  disabled_if: { field: 'lock', equals: true } },
                { name: 'note', label: '备注', type: 'text',
                  disabled_if: { field: 'lock', in: [false] } },
            ],
            submit: { id: 's', label: '提交', action: 'command',
                      command: 'personal_package' },
        }, (action) => actions.push(action));
        const inputs = body.querySelectorAll('.desk-module-form-input');
        expect(inputs[1].disabled).toBe(true);
        expect(inputs[2].disabled).toBe(false);
        // 禁用字段不参与必填校验，也不进入 payload
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(1);
        expect(actions[0].payload).toEqual({ lock: true, note: '' });
        inputs[0].checked = false;
        inputs[0].dispatch('change');
        expect(inputs[1].disabled).toBe(false);
        expect(inputs[2].disabled).toBe(true);
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(2);
        expect(actions[1].payload).toEqual({ lock: false, code: 'rb' });
        void stub;
    });

    it('panel action payload and message templates read form values', async () => {
        const stub = installDom();
        const { buildModulePanelBody } = await import('../src/desk/module-panel');
        const actions: any[] = [];
        const body = buildModulePanelBody({
            id: 'form', label: '配置', format: 'form',
            fields: [
                { name: 'mode', label: '模式', type: 'select',
                  default: 'custom', options: [
                      { value: 'basic', label: '基础' },
                      { value: 'custom', label: '自定义' }] },
                { name: 'count', label: '数量', type: 'number', default: 5 },
            ],
            submit: { id: 's', label: '提交', action: 'notify',
                      message: '提交 {{mode}}/{{count}}' },
            actions: [
                { id: 'run', label: '执行', action: 'command',
                  command: 'personal_package',
                  payload: {
                      action: 'lookup', mode: '{{mode}}',
                      count: '{{count}}', text: 'm={{mode}}',
                  } },
                { id: 'msg', label: '提示', action: 'notify',
                  message: '模式={{mode}} 数量={{count}}' },
            ],
        }, (action) => actions.push(action));
        const inputs = body.querySelectorAll('.desk-module-form-input');
        const buttons = body.querySelectorAll('.desk-module-action');
        expect(buttons.length).toBe(2);
        buttons[0].click();
        expect(actions[0].payload).toEqual({
            action: 'lookup', mode: 'custom', count: 5, text: 'm=custom',
        });
        buttons[1].click();
        expect(actions[1].message).toBe('模式=custom 数量=5');
        inputs[0].value = 'basic';
        inputs[0].dispatch('change');
        inputs[1].value = '12';
        inputs[1].dispatch('input');
        buttons[0].click();
        expect(actions[2].payload).toEqual({
            action: 'lookup', mode: 'basic', count: 12, text: 'm=basic',
        });
        body.querySelector('.desk-module-submit')!.click();
        expect(actions[3].message).toBe('提交 basic/12');
        void stub;
    });

    it('form remember persists values in localStorage per module panel', async () => {
        const stub = installDom();
        const { buildModulePanelBody } = await import('../src/desk/module-panel');
        const panel = {
            id: 'settings', module: 'demo', label: '配置', format: 'form',
            remember: true,
            fields: [
                { name: 'code', label: '代码', type: 'text', default: 'rb' },
                { name: 'all', label: '全部', type: 'checkbox' },
            ],
            submit: { id: 's', label: '提交', action: 'notify', message: 'ok' },
        };
        let body = buildModulePanelBody(panel, () => {});
        let inputs = body.querySelectorAll('.desk-module-form-input');
        inputs[0].value = 'ag2610';
        inputs[0].dispatch('change');
        inputs[1].checked = true;
        inputs[1].dispatch('change');
        const storage = (globalThis as any).window.localStorage;
        const key = 'minibt.module.form.demo.settings';
        expect(String(storage.getItem(key))).toContain('ag2610');

        const actions: any[] = [];
        body = buildModulePanelBody(panel, (action) => actions.push(action));
        inputs = body.querySelectorAll('.desk-module-form-input');
        expect(inputs[0].value).toBe('ag2610');
        expect(inputs[1].checked).toBe(true);
        // 清空已记住 → 恢复默认值并删除本地存储
        const reset = body.querySelector('.desk-module-form-reset');
        expect(reset).toBeTruthy();
        reset!.click();
        expect(inputs[0].value).toBe('rb');
        expect(inputs[1].checked).toBe(false);
        expect(storage.getItem(key)).toBeNull();
        inputs[0].value = 'ag2610';
        inputs[0].dispatch('change');
        inputs[1].checked = true;
        inputs[1].dispatch('change');
        body.querySelector('.desk-module-submit')!.click();
        expect(actions[0].payload).toEqual({ code: 'ag2610', all: true });

        const plain = { ...panel, id: 'settings2', remember: false };
        const plainBody = buildModulePanelBody(plain, () => {});
        const plainInputs = plainBody.querySelectorAll('.desk-module-form-input');
        plainInputs[0].value = 'x';
        plainInputs[0].dispatch('change');
        expect(storage.getItem('minibt.module.form.demo.settings2'))
            .toBeNull();
        void stub;
    });

    it('form secret fields and remember:false are not persisted', async () => {
        const stub = installDom();
        const { buildModulePanelBody } = await import('../src/desk/module-panel');
        const storage = (globalThis as any).window.localStorage;
        const panel = {
            id: 'secret-panel', module: 'demo', label: '配置', format: 'form',
            remember: true,
            fields: [
                { name: 'token', label: '令牌', type: 'text', secret: true },
                { name: 'password', label: '密码', type: 'password' },
                { name: 'code', label: '代码', type: 'text', default: 'rb' },
                { name: 'temp', label: '临时', type: 'text', default: 'x',
                  remember: false },
            ],
            submit: { id: 's', label: '提交', action: 'notify', message: 'ok' },
        };
        let body = buildModulePanelBody(panel, () => {});
        let inputs = body.querySelectorAll('.desk-module-form-input');
        expect(inputs[1].type).toBe('password');
        inputs[0].value = 'SECRET';
        inputs[0].dispatch('change');
        inputs[1].value = 'PASSWORD';
        inputs[1].dispatch('change');
        inputs[2].value = 'ag';
        inputs[2].dispatch('change');
        inputs[3].value = 'temp';
        inputs[3].dispatch('change');
        const saved = JSON.parse(String(storage.getItem(
            'minibt.module.form.demo.secret-panel')));
        expect(saved).toEqual({ code: 'ag' });

        body = buildModulePanelBody(panel, () => {});
        inputs = body.querySelectorAll('.desk-module-form-input');
        expect(inputs[0].value).toBe('');
        expect(inputs[1].value).toBe('');
        expect(inputs[2].value).toBe('ag');
        expect(inputs[3].value).toBe('x');

        // 面板未开启时，字段级 remember: true 可单独选择记住
        const optPanel = {
            ...panel, id: 'opt', remember: false,
            fields: [
                { name: 'a', label: 'A', type: 'text', remember: true },
                { name: 'b', label: 'B', type: 'text' },
            ],
        };
        body = buildModulePanelBody(optPanel, () => {});
        inputs = body.querySelectorAll('.desk-module-form-input');
        inputs[0].value = 'keep';
        inputs[0].dispatch('change');
        inputs[1].value = 'drop';
        inputs[1].dispatch('change');
        const optSaved = JSON.parse(String(storage.getItem(
            'minibt.module.form.demo.opt')));
        expect(optSaved).toEqual({ a: 'keep' });
        void stub;
    });

    it('form enforces number min/max, length and pattern constraints', async () => {
        const stub = installDom();
        const { buildModulePanelBody } = await import('../src/desk/module-panel');
        const actions: any[] = [];
        const body = buildModulePanelBody({
            id: 'form', label: '校验', format: 'form',
            fields: [
                { name: 'count', label: '数量', type: 'number', default: 5,
                  min: 1, max: 10 },
                { name: 'code', label: '代码', type: 'text', default: 'ABC',
                  min_length: 3, max_length: 8, pattern: '^[A-Z]+$' },
            ],
            submit: { id: 's', label: '提交', action: 'notify', message: 'ok' },
        }, (action) => actions.push(action));
        const inputs = body.querySelectorAll('.desk-module-form-input');
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(1);
        expect(actions[0].payload).toEqual({ count: 5, code: 'ABC' });

        inputs[0].value = '11';
        inputs[0].dispatch('change');
        inputs[1].value = 'ab';
        inputs[1].dispatch('change');
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(1);
        const text = String(body.querySelector('.desk-module-form-error')?.textContent || '');
        expect(text).toContain('数量 不能大于 10');
        expect(text).toContain('代码 至少 3 个字符');
        expect(text).toContain('代码 格式不匹配');

        inputs[0].value = '0';
        inputs[1].value = 'XYZ';
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(1);
        expect(String(body.querySelector('.desk-module-form-error')?.textContent || ''))
            .toContain('数量 不能小于 1');

        inputs[0].value = '8';
        inputs[1].value = 'XYZ';
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(2);
        expect(actions[1].payload).toEqual({ count: 8, code: 'XYZ' });
        void stub;
    });

    it('form enforces integer, step and field comparison constraints', async () => {
        const stub = installDom();
        const { buildModulePanelBody } = await import('../src/desk/module-panel');
        const actions: any[] = [];
        const body = buildModulePanelBody({
            id: 'form', label: '校验', format: 'form',
            fields: [
                { name: 'base', label: '基准', type: 'number', default: 10 },
                { name: 'cap', label: '上限', type: 'number', default: 30 },
                { name: 'total', label: '总数', type: 'number', default: 20,
                  min_field: 'base', max_field: 'cap' },
                { name: 'qty', label: '步长', type: 'number', default: 10,
                  step: 5 },
                { name: 'lots', label: '手数', type: 'number', default: 2,
                  integer: true },
            ],
            submit: { id: 's', label: '提交', action: 'notify', message: 'ok' },
        }, (action) => actions.push(action));
        const inputs = body.querySelectorAll('.desk-module-form-input');
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(1);
        expect(actions[0].payload).toEqual({
            base: 10, cap: 30, total: 20, qty: 10, lots: 2,
        });

        inputs[0].value = '25';
        inputs[1].value = '15';
        inputs[2].value = '20';
        inputs[3].value = '12';
        inputs[4].value = '2.5';
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(1);
        const text = String(body.querySelector('.desk-module-form-error')?.textContent || '');
        expect(text).toContain('总数 不能小于 base');
        expect(text).toContain('总数 不能大于 cap');
        expect(text).toContain('步长 必须是 5 的倍数');
        expect(text).toContain('手数 必须是整数');

        inputs[0].value = '10';
        inputs[1].value = '30';
        inputs[2].value = '20';
        inputs[3].value = '15';
        inputs[4].value = '3';
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(2);
        expect(actions[1].payload).toEqual({
            base: 10, cap: 30, total: 20, qty: 15, lots: 3,
        });
        void stub;
    });

    it('form required_if and help text', async () => {
        const stub = installDom();
        const { buildModulePanelBody } = await import('../src/desk/module-panel');
        const actions: any[] = [];
        const body = buildModulePanelBody({
            id: 'form', label: '配置', format: 'form',
            fields: [
                { name: 'mode', label: '模式', type: 'select',
                  default: 'basic', options: [
                      { value: 'basic', label: '基础' },
                      { value: 'custom', label: '自定义' }] },
                { name: 'note', label: '备注', type: 'text',
                  required_if: { field: 'mode', equals: 'custom' },
                  help: '模式为 custom 时必填' },
            ],
            submit: { id: 's', label: '提交', action: 'notify', message: 'ok' },
        }, (action) => actions.push(action));
        expect(body.querySelector('.desk-module-form-help')?.textContent)
            .toBe('模式为 custom 时必填');
        const inputs = body.querySelectorAll('.desk-module-form-input');
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(1);
        expect(actions[0].payload).toEqual({ mode: 'basic', note: '' });

        inputs[0].value = 'custom';
        inputs[0].dispatch('change');
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(1);
        expect(body.querySelector('.desk-module-form-error')?.textContent)
            .toContain('备注 为必填');
        inputs[1].value = 'hello';
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(2);
        expect(actions[1].payload).toEqual({ mode: 'custom', note: 'hello' });
        void stub;
    });

    it('form validates required fields and marks submit from form', async () => {
        const stub = installDom();
        const { buildModulePanelBody } = await import('../src/desk/module-panel');
        const actions: any[] = [];
        const body = buildModulePanelBody({
            id: 'form', label: '查询', format: 'form',
            fields: [
                { name: 'code', label: '代码', type: 'text', required: true },
            ],
            submit: { id: 's', label: '查询', action: 'command',
                      command: 'chart_open', requires_confirm: true },
        }, (action) => actions.push(action));
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(0);
        expect(body.querySelector('.desk-module-form-error')?.textContent)
            .toContain('代码');
        const input = body.querySelector('.desk-module-form-input') as HTMLInputElement;
        input.value = 'rb2610';
        body.querySelector('.desk-module-submit')!.click();
        expect(actions.length).toBe(1);
        expect(actions[0].from_form).toBe(true);
        expect(actions[0].requires_confirm).toBe(true);
        expect(actions[0].payload.code).toBe('rb2610');
        void stub;
    });
});

/**
 * Phase 0：统一 UI 对话框（uiConfirm / uiAlert / uiPrompt）✓
 */
import { afterEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';
import { setAppLanguage } from '../src/desk/app-language';
import { uiAlert, uiConfirm, uiPrompt } from '../src/desk/ui-dialogs';

afterEach(() => { setAppLanguage('zh'); });

describe('ui-dialogs：统一模态弹窗（Phase 0）', () => {
    it('uiConfirm：en 下标题/按钮为英文，点确定 → true，点取消 → false', async () => {
        const { body } = installDom();
        setAppLanguage('en');

        const first = uiConfirm('Delete this layout?', { danger: true });
        expect(body.children.length).toBe(1);
        const overlay = body.children[0];
        expect(overlay.className).toContain('desk-modal-overlay');
        const box = overlay.children[0];
        expect(box.className).toContain('desk-ui-dialog');
        expect(box.children[0].textContent).toBe('Confirm');
        expect(box.children[1].textContent).toBe('Delete this layout?');
        const foot = box.children[2];
        expect(foot.children[0].textContent).toBe('Cancel');
        expect(foot.children[1].textContent).toBe('OK');
        expect(foot.children[1].className).toContain('sell');
        foot.children[1].click();
        await expect(first).resolves.toBe(true);
        expect(body.children.length).toBe(0);

        const second = uiConfirm('Delete?');
        body.children[0].children[0].children[2].children[0].click();
        await expect(second).resolves.toBe(false);
    });

    it('uiConfirm：zh 下走中文字典（确认 / 取消 / 确定）', async () => {
        const { body } = installDom();
        setAppLanguage('zh');
        const pending = uiConfirm('确定删除？');
        const box = body.children[0].children[0];
        expect(box.children[0].textContent).toBe('确认');
        const foot = box.children[2];
        expect(foot.children[0].textContent).toBe('取消');
        expect(foot.children[1].textContent).toBe('确定');
        foot.children[1].click();
        await expect(pending).resolves.toBe(true);
    });

    it('uiAlert：单个确定按钮，点击后 resolve', async () => {
        const { body } = installDom();
        setAppLanguage('en');
        const pending = uiAlert('Saved');
        const box = body.children[0].children[0];
        expect(box.children[0].textContent).toBe('Notice');
        expect(box.children[1].textContent).toBe('Saved');
        const foot = box.children[2];
        expect(foot.children.length).toBe(1);
        expect(foot.children[0].textContent).toBe('OK');
        foot.children[0].click();
        await expect(pending).resolves.toBeUndefined();
    });

    it('uiPrompt：输入框取值，确定 → 字符串；取消 → null', async () => {
        const { body } = installDom();
        setAppLanguage('en');

        const pending = uiPrompt('Layout name', { value: 'old', placeholder: 'Name' });
        const box = body.children[0].children[0];
        expect(box.children[0].textContent).toBe('Input');
        const input = box.children[2];
        expect(input.value).toBe('old');
        expect(input.placeholder).toBe('Name');
        input.value = 'My Layout';
        box.children[3].children[1].click();
        await expect(pending).resolves.toBe('My Layout');

        const cancelled = uiPrompt('Layout name');
        body.children[0].children[0].children[3].children[0].click();
        await expect(cancelled).resolves.toBeNull();
    });
});
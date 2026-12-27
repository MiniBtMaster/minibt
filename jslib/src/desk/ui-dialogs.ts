/**
 * desk 统一 UI 对话框（Phase 0 i18n）✓
 *
 * 替代 `window.confirm / alert / prompt`：
 * - 原生弹窗的按钮文字跟随浏览器/系统语言，无法跟 `app_lang` 切换；
 * - 这里走 desk 自有模态（复用 `.desk-modal-overlay` / `.desk-modal` 样式），
 *   标题与按钮默认文案走 `t('common.*')`，中文 / 英文都正确。
 *
 * 用法：
 *   if (!(await uiConfirm('确定删除？', { danger: true }))) return;
 *   await uiAlert('已保存');
 *   const name = await uiPrompt('布局名称', { value: oldName });
 */
import { t } from './i18n';
import { translateUiText } from './ui-i18n';

export interface UiConfirmOptions {
    /** 标题（默认 t('common.confirm')） */
    title?: string;
    /** 确定按钮文字（默认 t('common.ok')） */
    confirmText?: string;
    /** 取消按钮文字（默认 t('common.cancel')） */
    cancelText?: string;
    /** 危险操作：确定按钮标红 ✓ */
    danger?: boolean;
}

export interface UiAlertOptions {
    title?: string;
    okText?: string;
}

export interface UiPromptOptions {
    title?: string;
    okText?: string;
    cancelText?: string;
    placeholder?: string;
    /** 初始值 */
    value?: string;
}

interface DialogChoice {
    ok: boolean;
    value: string;
}

interface OpenDialogOptions {
    title: string;
    message: string;
    okText: string;
    cancelText?: string;
    danger?: boolean;
    withInput?: boolean;
    inputValue?: string;
    placeholder?: string;
}

function openUiDialog(opt: OpenDialogOptions): Promise<DialogChoice> {
    return new Promise((resolve) => {
        const overlay = document.createElement('div');
        overlay.className = 'desk-modal-overlay';
        const box = document.createElement('div');
        box.className = 'desk-modal desk-ui-dialog';
        box.setAttribute('role', 'dialog');
        box.setAttribute('aria-modal', 'true');

        const title = document.createElement('div');
        title.className = 'desk-modal-title';
        title.textContent = translateUiText(opt.title);
        box.appendChild(title);

        const message = document.createElement('div');
        message.className = 'desk-ui-dialog-message';
        message.textContent = translateUiText(opt.message);
        box.appendChild(message);

        let input: HTMLInputElement | null = null;
        if (opt.withInput) {
            input = document.createElement('input');
            input.className = 'desk-input desk-ui-dialog-input';
            input.type = 'text';
            input.value = opt.inputValue ?? '';
            if (opt.placeholder) input.placeholder = translateUiText(opt.placeholder);
            box.appendChild(input);
        }

        const foot = document.createElement('div');
        foot.className = 'desk-modal-foot';
        let cancel: HTMLButtonElement | null = null;
        if (opt.cancelText) {
            cancel = document.createElement('button');
            cancel.className = 'desk-book-btn plain';
            cancel.textContent = translateUiText(opt.cancelText);
            foot.appendChild(cancel);
        }
        const ok = document.createElement('button');
        ok.className = `desk-book-btn ${opt.danger ? 'sell' : 'flat'}`;
        ok.textContent = translateUiText(opt.okText);
        foot.appendChild(ok);
        box.appendChild(foot);
        overlay.appendChild(box);

        let settled = false;
        const finish = (choice: DialogChoice): void => {
            if (settled) return;
            settled = true;
            try { overlay.remove(); } catch { /* ignore */ }
            try { document.removeEventListener('keydown', onKey); } catch { /* ignore */ }
            resolve(choice);
        };
        function onKey(event: KeyboardEvent): void {
            if (event.key === 'Escape') {
                finish({ ok: false, value: '' });
            } else if (event.key === 'Enter' && !opt.withInput) {
                finish({ ok: true, value: '' });
            }
        }
        ok.addEventListener('click', () => {
            finish({ ok: true, value: input ? input.value : '' });
        });
        cancel?.addEventListener('click', () => {
            finish({ ok: false, value: '' });
        });
        overlay.addEventListener('click', (event) => {
            if (event.target === overlay) finish({ ok: false, value: '' });
        });
        try { document.addEventListener('keydown', onKey); } catch { /* ignore stub */ }
        document.body.appendChild(overlay);
        try { (input || ok).focus(); } catch { /* ignore */ }
        if (input) {
            try { input.select(); } catch { /* ignore */ }
        }
    });
}

/** 确认框：点击确定 → true；取消 / Esc / 点遮罩 → false ✓ */
export async function uiConfirm(
    message: string, options: UiConfirmOptions = {},
): Promise<boolean> {
    const choice = await openUiDialog({
        title: options.title ?? t('common.confirm'),
        message,
        okText: options.confirmText ?? t('common.ok'),
        cancelText: options.cancelText ?? t('common.cancel'),
        danger: options.danger,
    });
    return choice.ok;
}

/** 提示框：只有一个「确定」按钮 ✓ */
export async function uiAlert(
    message: string, options: UiAlertOptions = {},
): Promise<void> {
    await openUiDialog({
        title: options.title ?? t('common.notice'),
        message,
        okText: options.okText ?? t('common.ok'),
    });
}

/** 输入框：确定 → 输入内容（可空串）；取消 / Esc → null ✓ */
export async function uiPrompt(
    message: string, options: UiPromptOptions = {},
): Promise<string | null> {
    const choice = await openUiDialog({
        title: options.title ?? t('common.input'),
        message,
        withInput: true,
        inputValue: options.value,
        placeholder: options.placeholder,
        okText: options.okText ?? t('common.ok'),
        cancelText: options.cancelText ?? t('common.cancel'),
    });
    return choice.ok ? choice.value : null;
}
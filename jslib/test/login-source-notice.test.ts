import { describe, expect, it, vi } from 'vitest';
import { installDom } from './dom';
import { LoginDialog } from '../src/desk/login-dialog';

describe('登录框：行情源重连错误与倒计时', () => {
    it('setSourceNotice 切到对应 tab、显示错误并每秒更新自动重试倒计时', () => {
        installDom();
        vi.useFakeTimers();
        vi.setSystemTime(new Date('2026-12-24T10:00:00Z'));
        const proto = LoginDialog.prototype as unknown as Record<string, any>;
        const status = { textContent: '', className: '' };
        const fake: Record<string, any> = {
            kind: 'futures',
            status,
            sourceNoticeTimer: 0,
            _stopSourceNotice: proto._stopSourceNotice,
            setKind(kind: string) { this.kind = kind; },
        };
        const retryAt = Math.floor(Date.now() / 1000) + 6;
        proto.setSourceNotice.call(fake, 'stocks', 'FutuOpenD 重连失败', retryAt);
        expect(fake.kind).toBe('stocks');
        expect(status.className).toContain('error');
        expect(status.textContent).toContain('FutuOpenD 重连失败');
        expect(status.textContent).toMatch(/[56]s 后自动重试/);
        expect(fake.sourceNoticeTimer).toBeTruthy();
        vi.advanceTimersByTime(2000);
        expect(status.textContent).toMatch(/[34]s 后自动重试/);
        vi.advanceTimersByTime(6000);
        expect(status.textContent).toContain('正在重试');
        proto._stopSourceNotice.call(fake);
        expect(fake.sourceNoticeTimer).toBe(0);
        vi.useRealTimers();
    });
});

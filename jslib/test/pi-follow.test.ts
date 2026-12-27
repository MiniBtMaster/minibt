import { describe, expect, it } from 'vitest';
import {
    followLabel, normalizePiFollow, sameFsPath,
} from '../src/desk/pi-follow';

describe('PI 跟随文件位置事件', () => {
    it('normalizes file / line / action and ignores invalid payloads', () => {
        expect(normalizePiFollow(null)).toBeNull();
        expect(normalizePiFollow({file: ''})).toBeNull();
        const loc = normalizePiFollow({
            file: 'C:\repo\a.py', line: 12, column: 3,
            endLine: 14, endColumn: 2, action: 'edit', tool: 'write_file',
        });
        expect(loc).toEqual({
            path: 'C:\repo\a.py', line: 12, column: 3,
            endLine: 14, endColumn: 2, action: 'edit', tool: 'write_file',
        });
        const defaults = normalizePiFollow({path: '/tmp/x.py', line: -2});
        expect(defaults?.line).toBe(0);
        expect(defaults?.endLine).toBe(0);
        expect(defaults?.action).toBe('read');
    });

    it('compares Windows paths case-insensitively and formats status', () => {
        expect(sameFsPath(String.raw`C:\Repo\A.py`, 'c:/repo/a.py')).toBe(true);
        expect(sameFsPath('a.py', 'b.py')).toBe(false);
        expect(followLabel({
            path: String.raw`C:\repo\agent.py`, line: 41, column: 0,
            endLine: 41, endColumn: 0, action: 'edit', tool: 'write_file',
        })).toBe('编辑 agent.py:42');
    });
});

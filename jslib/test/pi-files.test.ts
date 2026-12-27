import { describe, expect, it } from 'vitest';
import {
    fileChangeTotals, normalizeFileChanges,
} from '../src/desk/pi-files';

describe('PI 回答后的文件已更改摘要', () => {
    it('normalizes and merges same-file changes', () => {
        const files = normalizeFileChanges([
            {path: String.raw`C:\repo\a.py`, name: 'a.py',
             relative: String.raw`.\a.py`,
             added: 10, removed: 2, line: 3, checkpoint: 'cp1'},
            {path: 'c:/repo/A.py', added: 5, removed: 1, line: 7,
             checkpoint: 'cp2'},
            {path: String.raw`C:\repo\b.py`, name: 'b.py', added: 0, removed: 3},
            null,
            {path: ''},
        ]);
        expect(files).toHaveLength(2);
        expect(files[0].name).toBe('a.py');
        expect(files[0].added).toBe(15);
        expect(files[0].removed).toBe(3);
        expect(files[0].line).toBe(7);
        expect(files[0].checkpoint).toBe('cp2');
        expect(files[1].name).toBe('b.py');
        expect(fileChangeTotals(files)).toEqual({
            count: 2, added: 15, removed: 6,
        });
    });
});

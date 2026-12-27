/**
 * 时间轴压缩（去休市缺口）—— **信号箭头**也必须换成画布时间 ✓
 *
 * 用户 2026-12-26 截图：本地图表先开 `l2609_60` 再开 `DCE.l2609_60` →
 *   K 线（画布时间）挤在左边，S/B 箭头（**真实时间**）铺满全屏，完全对不上。
 *
 * 根因：`indicator.ts` 里
 *   * `_applyShapeRows()`（自定义序列画箭头，主路径）setData 的 `rows[i].time` 是真实时间；
 *   * `_applyMarkers()`（原生 markers 兜底）`time: marker.time as never` 也没换。
 * 而 `_lineDataFor()` / `applyLast()` 是走了 `_chartTime` 的 → 所以只有箭头错 ✗
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';

const IND = readFileSync('src/desk/indicator.ts', 'utf8')
    .replace(/\r\n/g, '\n');

function block(startMarker: string, length = 2600): string {
    const at = IND.indexOf(startMarker);
    expect(at).toBeGreaterThan(0);
    return IND.slice(at, at + length);
}

describe('时间轴压缩：信号箭头也要用画布时间 ✓', () => {
    it('★ 自定义序列（shapeRows 箭头）→ 过 _mapRows 统一映射 ✓', () => {
        const body = block('private _applyShapeRows(');
        expect(body).toContain('this._mapRows(rows)');
        // 必须在 `_clipToBars` 之后、`nextSig` / `setData` 之前换算
        const atClip = body.indexOf('this._clipToBars(rows)');
        const atMap = body.indexOf('this._mapRows(rows)');
        const atSig = body.indexOf('nextSig = JSON.stringify(rows)');
        expect(atClip).toBeGreaterThan(-1);
        expect(atMap).toBeGreaterThan(atClip);
        expect(atSig).toBeGreaterThan(atMap);
    });

    it('★ 原生 markers 兜底 → 过 _mapRows 统一映射 ✓', () => {
        const body = block('private _applyMarkers(');
        expect(body).toContain('this._mapRows(clipped)');
        expect(body).toContain('time: marker.time as never');
        // 旧写法（裸 marker.time 直接 setData）必须消失
        expect(body).not.toContain('time: this._chartTime(Number(marker.time))');
    });

    it('★ _mapRows 同时支持数组形态与对象形态 ✓', () => {
        const body = block('private _mapRows(', 1600);
        expect(body).toContain('Array.isArray(row)');
        expect(body).toContain("typeof row === 'object' && 'time' in row");
        expect(body).toContain('this._chartTime(Number(row[0]))');
        expect(body).toContain('this._chartTime(Number(entry.time))');
    });

    it('★ 指标线 / 增量路径原本就要换（回归保护）✓', () => {
        expect(IND).toContain('this._mapRows(rows) as Array<');
        expect(IND).toContain('const time = this._chartTime(rawTime);');
        expect(IND).toContain('private _chartTime(time: number): number {');
    });

    it('★ 扫描：LWC 对象行不得出现裸 `time: xxx.time as never`（白名单已映射行）✓', () => {
        // markers 已由 `_mapRows(clipped)` 映射，因此允许 marker.time 白名单
        const allowed = ['time: marker.time as never'];
        const offenders: string[] = [];
        IND.split('\n').forEach((line, index) => {
            const m = /\btime:\s*([\w$.?]+)\.time as never/.exec(line);
            if (!m) return;
            if (allowed.some((ok) => line.includes(ok))) return;
            offenders.push(`${index + 1}: ${line.trim()}`);
        });
        expect(offenders).toEqual([]);
    });
});


describe('时间轴压缩：读侧 param.time 必须换回真实时间 ✓', () => {
    const pages = ['src/desk/chart-page.ts', 'src/desk/local-chart-page.ts'];
    for (const file of pages) {
        it(`${file} 中实际使用的 param.time 附近必须有 _toRealTime/_realTimeOf`, () => {
            const lines = readFileSync(file, 'utf8').replace(/\r\n/g, '\n')
                .split('\n');
            const offenders: string[] = [];
            lines.forEach((line, index) => {
                const trimmed = line.trim();
                if (trimmed.startsWith('//') || trimmed.startsWith('*')
                        || trimmed.startsWith('/*')) return;
                if (!/\bparam(?:\.|\?)\.time\b/.test(line)) return;
                const window = lines.slice(Math.max(0, index - 4),
                    Math.min(lines.length, index + 24)).join('\n');
                if (!window.includes('_toRealTime(')
                        && !window.includes('_realTimeOf(')) {
                    offenders.push(`${index + 1}: ${trimmed}`);
                }
            });
            expect(offenders).toEqual([]);
        });
    }
});

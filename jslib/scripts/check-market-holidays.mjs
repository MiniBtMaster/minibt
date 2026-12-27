#!/usr/bin/env node
/**
 * CI 漂移检查：`minibt/desk/market_holidays.json` 必须与前端生成文件一致 ✓
 *
 * 用法（在 jslib 目录）：
 *   node scripts/check-market-holidays.mjs
 *
 * 失败时提示运行 `npm run sync:holidays` ✓
 */
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..', '..');
const source = resolve(root, 'minibt', 'desk', 'market_holidays.json');
const target = resolve(root, 'jslib', 'src', 'desk',
    'market-holidays-data.ts');

const json = JSON.parse(readFileSync(source, 'utf8'));
const ts = readFileSync(target, 'utf8');
const marker = ts.indexOf('= ');
if (marker < 0) {
    console.error('[check-market-holidays] market-holidays-data.ts 格式异常');
    process.exit(1);
}
let embedded;
try {
    embedded = JSON.parse(ts.slice(marker + 2).replace(/;\s*$/, ''));
} catch (error) {
    console.error('[check-market-holidays] 无法解析前端数据：', error);
    process.exit(1);
}
const problems = [];
if (JSON.stringify(embedded) !== JSON.stringify(json)) {
    problems.push('front/back 节假日 JSON 不同步（运行 npm run sync:holidays）');
}
for (const market of ['CN', 'HK', 'US']) {
    const years = new Set((json.holidays?.[market] || [])
        .map((item) => String(item).slice(0, 4)));
    if (!years.has('2027')) problems.push(`${market} 缺少 2027 年安排`);
    if (!(json.holidays?.[market] || []).length) {
        problems.push(`${market} 节假日为空`);
    }
}
if (problems.length) {
    for (const item of problems) {
        console.error(`[check-market-holidays] ${item}`);
    }
    process.exit(1);
}
console.log('[check-market-holidays] ok：节假日配置与前端数据同步');

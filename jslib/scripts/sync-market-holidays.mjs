#!/usr/bin/env node
/**
 * 把后端维护的 `minibt/desk/market_holidays.json` 同步为前端 TS 数据 ✓
 *
 * 用法（在 jslib 目录）：
 *   node scripts/sync-market-holidays.mjs
 *
 * 每年只需改 JSON，然后跑一次本脚本；`heatmap-followup18` 测试会校验
 * 两者同步，忘记跑会直接报错提示 ✓
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..', '..');
const source = resolve(root, 'minibt', 'desk', 'market_holidays.json');
const target = resolve(root, 'jslib', 'src', 'desk',
    'market-holidays-data.ts');

const data = JSON.parse(readFileSync(source, 'utf8'));
const body = JSON.stringify(data, null, 2);
const content = `/**
 * 由 \`minibt/desk/market_holidays.json\` 生成（\`node scripts/sync-market-holidays.mjs\`）✓
 *
 * 不要手改本文件：修改 JSON 后重新运行脚本（前端测试会校验同步）✓
 */
export const MARKET_HOLIDAY_DATA = ${body};
`;
writeFileSync(target, content, 'utf8');
console.log(`[sync-market-holidays] wrote ${target}`);

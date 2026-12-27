/** 单个 rollup 配置项构建（独立进程，避免多入口累计内存 OOM） */
import configs from '../rollup.config.mjs';
import { rollup } from 'rollup';

const index = Number(process.argv[2]);
const cfg = Array.isArray(configs) ? configs[index] : null;
if (!cfg) {
    console.error(`[build] invalid config index: ${process.argv[2]}`);
    process.exit(2);
}
const started = Date.now();
const bundle = await rollup(cfg);
await bundle.write(cfg.output);
await bundle.close();
const file = cfg.output && cfg.output.file ? cfg.output.file : '';
console.log(`[build] ${cfg.input} -> ${file} (${((Date.now() - started) / 1000).toFixed(1)}s)`);

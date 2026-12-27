/** 单个入口 rollup.watch 子进程（由 watch-one.mjs 启动） */
import configs from '../rollup.config.mjs';
import { watch } from 'rollup';

const index = Number(process.argv[2]);
const cfg = configs[index];
if (!cfg) process.exit(2);
const watcher = watch({
    ...cfg,
    watch: { clearScreen: false, buildDelay: 150 },
});
watcher.on('event', (event) => {
    if (event.code === 'END') {
        console.log(`[watch] rebuilt ${cfg.output?.file}`);
    } else if (event.code === 'ERROR') {
        console.error('[watch] build error:', event.error?.message || event.error);
    }
});

/** 价格预警 / 本地预警的前端提示音（WebAudio，无外部依赖 ✓） */

let soundEnabled = true;

export function setAlertSoundEnabled(enabled: boolean): void {
    soundEnabled = enabled !== false;
}

export function isAlertSoundEnabled(): boolean {
    return soundEnabled;
}

export function playAlertBeep(): boolean {
    if (!soundEnabled) return false;
    try {
        const scope = window as unknown as {
            AudioContext?: typeof AudioContext;
            webkitAudioContext?: typeof AudioContext;
        };
        const Ctor = scope.AudioContext || scope.webkitAudioContext;
        if (!Ctor) return false;
        const ctx = new Ctor();
        const now = ctx.currentTime;
        const gain = ctx.createGain();
        gain.gain.setValueAtTime(0.0001, now);
        gain.gain.exponentialRampToValueAtTime(0.18, now + 0.015);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.28);
        gain.connect(ctx.destination);
        for (const [freq, start] of [[880, 0], [1320, 0.16]] as const) {
            const osc = ctx.createOscillator();
            osc.type = 'sine';
            osc.frequency.value = freq;
            osc.connect(gain);
            osc.start(now + start);
            osc.stop(now + start + 0.18);
        }
        try {
            window.setTimeout(() => {
                void ctx.close?.();
            }, 600);
        } catch { /* ignore */ }
        return true;
    } catch {
        return false;
    }
}

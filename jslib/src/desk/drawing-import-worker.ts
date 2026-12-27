/** Item 9：大文件画线包后台解码 worker ✓ */
self.onmessage = (event: MessageEvent) => {
    try {
        const text = String(event.data?.text || '');
        const parsed = JSON.parse(text);
        self.postMessage({ ok: true, bundle: parsed });
    } catch (error) {
        self.postMessage({ ok: false, error: String(error) });
    }
};

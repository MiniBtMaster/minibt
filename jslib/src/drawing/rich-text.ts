/** Item 11：注解富文本解析（{c:#f00}/{b}/{u}/{i}/**bold**）✓ */
export interface RichRun {
    text: string; color?: string; bold?: boolean; italic?: boolean;
    underline?: boolean;
}
export interface RichLine { runs: RichRun[] }

export function parseRichText(raw: string): RichLine[] {
    const lines: RichLine[] = [];
    for (const lineText of String(raw ?? '').split('\n')) {
        const runs: RichRun[] = [];
        let color: string | undefined;
        let bold = false, italic = false, underline = false;
        let buffer = '';
        const flush = () => {
            if (buffer) {
                runs.push({ text: buffer, color, bold, italic, underline });
                buffer = '';
            }
        };
        let i = 0;
        while (i < lineText.length) {
            const rest = lineText.slice(i);
            const tag = /^\{([a-z])(?::([^}]+))?\}/.exec(rest);
            if (tag) {
                flush();
                const kind = tag[1];
                if (kind === 'c') color = tag[2] || undefined;
                else if (kind === 'b') bold = true;
                else if (kind === 'u') underline = true;
                else if (kind === 'i') italic = true;
                i += tag[0].length;
                continue;
            }
            if (rest.startsWith('{/c}')) { flush(); color = undefined; i += 4; continue; }
            if (rest.startsWith('{/b}')) { flush(); bold = false; i += 4; continue; }
            if (rest.startsWith('{/u}')) { flush(); underline = false; i += 4; continue; }
            if (rest.startsWith('{/i}')) { flush(); italic = false; i += 4; continue; }
            if (rest.startsWith('**')) { flush(); bold = !bold; i += 2; continue; }
            if (rest.startsWith('__')) { flush(); underline = !underline; i += 2; continue; }
            buffer += lineText[i];
            i += 1;
        }
        flush();
        lines.push({ runs });
    }
    return lines;
}

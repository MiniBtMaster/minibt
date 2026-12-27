/**
 * 图表图标库：表情符号 / 贴纸 / 单色图标 ✓
 *
 * 贴纸和单色图标均为内置 SVG，不依赖外网资源，离线桌面端可用。
 * 贴纸使用彩色 SVG；单色图标使用 currentColor，深浅主题自动适配。
 */
export type ChartIconKind = 'emoji' | 'sticker' | 'icon';

export interface ChartIconChoice {
    kind: ChartIconKind;
    value: string;
    label?: string;
}

export interface StickerItem {
    id: string;
    label: string;
    svg: string;
}

export interface GlyphIconItem {
    id: string;
    label: string;
    svg: string;
}

export interface GlyphIconGroup {
    title: string;
    items: GlyphIconItem[];
}

const svgWrap = (viewBox: string, body: string, extra = ''): string =>
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${viewBox}" `
    + `width="100%" height="100%" ${extra}>${body}</svg>`;

const sticker = (id: string, label: string, body: string): StickerItem => ({
    id,
    label,
    svg: svgWrap('0 0 96 96', body,
        'preserveAspectRatio="xMidYMid meet"'),
});

export const MARKER_STICKERS: StickerItem[] = [
    sticker('fud', 'FUD', `
        <circle cx="48" cy="48" r="44" fill="#1266f1"/>
        <circle cx="48" cy="48" r="34" fill="#0b4bc4" stroke="#8fc4ff" stroke-width="3"/>
        <circle cx="48" cy="48" r="24" fill="#1266f1" stroke="#8fc4ff" stroke-width="2"/>
        <text x="48" y="44" text-anchor="middle" font-family="Arial Black,Arial,sans-serif"
              font-size="28" font-weight="900" fill="#ff9f1a" stroke="#7a3c00"
              stroke-width="2">FUD</text>
        <text x="48" y="69" text-anchor="middle" font-family="Arial Black,Arial,sans-serif"
              font-size="17" font-weight="900" fill="#ffd166" stroke="#7a3c00"
              stroke-width="2">FU D</text>`),
    sticker('rocket', '火箭', `
        <circle cx="48" cy="48" r="44" fill="#1769e0"/>
        <circle cx="48" cy="48" r="36" fill="#0c4eb6" stroke="#8dc8ff" stroke-width="2"/>
        <path d="M32 64 C44 58 52 49 61 36 C67 27 77 25 82 29
                 C80 43 71 54 58 63 C50 69 43 72 35 73 Z" fill="#f4f7ff"/>
        <path d="M50 53 C47 43 52 31 64 22 C70 29 72 40 67 51 Z" fill="#f4f7ff"/>
        <path d="M75 30 C81 22 86 20 89 21 C88 27 84 35 77 40 Z" fill="#ffcf4a"/>
        <path d="M36 30 C46 22 55 22 62 24 L80 23 L78 40
                 C68 33 57 30 47 31 Z" fill="#ff5a5f"/>
        <circle cx="52" cy="45" r="10" fill="#ffd166"/>
        <circle cx="49" cy="43" r="1.8" fill="#24324a"/>
        <circle cx="56" cy="43" r="1.8" fill="#24324a"/>
        <path d="M49 50 Q53 54 57 50" fill="none" stroke="#24324a"
              stroke-width="1.8" stroke-linecap="round"/>
        <path d="M29 68 L20 75 L31 79 L37 74 Z" fill="#ffcf4a"/>
        <path d="M32 76 C26 81 25 87 27 91 C34 87 38 82 39 77 Z" fill="#ff7a1a"/>`),
    sticker('bitcoin', '比特币', `
        <circle cx="48" cy="48" r="44" fill="#1769e0"/>
        <circle cx="48" cy="48" r="36" fill="#2f8cff" stroke="#b9e0ff" stroke-width="2"/>
        <g transform="translate(48 48) rotate(12)">
          <text x="0" y="17" text-anchor="middle"
                font-family="Arial Black,Arial,sans-serif" font-size="54"
                font-weight="900" fill="#fff">B</text>
          <rect x="-16" y="-37" width="7" height="18" rx="2" fill="#fff"/>
          <rect x="4" y="-37" width="7" height="18" rx="2" fill="#fff"/>
          <rect x="-16" y="21" width="7" height="18" rx="2" fill="#fff"/>
          <rect x="4" y="21" width="7" height="18" rx="2" fill="#fff"/>
        </g>`),
    sticker('sun', '太阳', `
        <g transform="translate(48 48)">
          <g stroke="#ff8a00" stroke-width="5" stroke-linecap="round">
            <path d="M0-43V-34"/><path d="M0 43V34"/>
            <path d="M-43 0H-34"/><path d="M43 0H34"/>
            <path d="M-30-30L-24-24"/><path d="M30 30L24 24"/>
            <path d="M30-30L24-24"/><path d="M-30 30L-24 24"/>
            <path d="M-40-14L-31-11"/><path d="M40 14L31 11"/>
            <path d="M-40 14L-31 11"/><path d="M40-14L31-11"/>
          </g>
          <circle cx="0" cy="0" r="28" fill="#ffd166" stroke="#ff8a00" stroke-width="3"/>
          <path d="M-10-7 Q-5-13 0-7 M10-7 Q5-13 0-7" fill="none"
                stroke="#7c3d00" stroke-width="3" stroke-linecap="round"/>
          <path d="M-10 9 Q0 22 10 9" fill="none" stroke="#7c3d00"
                stroke-width="3" stroke-linecap="round"/>
          <path d="M-8 0 H-2 M8 0 H2" stroke="#e06a00" stroke-width="2"/>
        </g>`),
    sticker('whale', '鲸鱼', `
        <circle cx="48" cy="48" r="44" fill="#0d74d6"/>
        <path d="M10 63 C20 40 43 35 62 44 C73 49 78 58 81 68
                 C68 72 56 69 48 61 C43 72 27 77 10 63 Z" fill="#38a9ff"/>
        <path d="M13 62 C25 69 34 67 40 61" fill="none" stroke="#bde8ff"
              stroke-width="3" stroke-linecap="round"/>
        <path d="M67 45 C72 35 76 35 82 28 C84 39 80 48 72 52 Z" fill="#38a9ff"/>
        <path d="M75 33 C72 24 76 17 84 13 C85 23 82 31 75 33 Z" fill="#8dd8ff"/>
        <circle cx="27" cy="55" r="2.4" fill="#082d5c"/>
        <path d="M21 62 Q27 67 33 62" fill="none" stroke="#082d5c"
              stroke-width="2" stroke-linecap="round"/>
        <text x="61" y="82" text-anchor="middle"
              font-family="Arial Black,Arial,sans-serif" font-size="15"
              font-weight="900" fill="#ff8fc8" stroke="#7a1450"
              stroke-width="1">Whale</text>`),
    sticker('wagmi', 'WAGMI', `
        <circle cx="48" cy="48" r="44" fill="#2b2352"/>
        <path d="M8 58 C24 48 29 31 43 18 C45 31 42 43 34 54
                 C46 50 59 42 72 30 C68 47 59 60 45 70 Z" fill="#ff9f1a"/>
        <path d="M32 76 C48 65 62 57 82 49 C74 66 60 78 42 82 Z" fill="#5bd6c8"/>
        <text x="48" y="44" text-anchor="middle"
              font-family="Arial Black,Arial,sans-serif" font-size="18"
              font-weight="900" fill="#62e6d2" stroke="#123b4a"
              stroke-width="2">WAGMI</text>
        <text x="48" y="68" text-anchor="middle"
              font-family="Arial Black,Arial,sans-serif" font-size="12"
              font-weight="900" fill="#ffb54a" stroke="#5a2600"
              stroke-width="1">WE ARE SO BACK</text>`),
    sticker('yolo', 'YOLO', `
        <circle cx="48" cy="48" r="44" fill="#103a26"/>
        <path d="M30 18 H66 L62 37 H34 Z" fill="#ffd166" stroke="#8c5b00" stroke-width="2"/>
        <path d="M40 37 H56 L53 66 H43 Z" fill="#f4b63f" stroke="#8c5b00" stroke-width="2"/>
        <path d="M42 38 H54 V58 H42 Z" fill="#e7a52b"/>
        <path d="M34 66 H62 L65 78 H31 Z" fill="#ffd166" stroke="#8c5b00" stroke-width="2"/>
        <text x="48" y="30" text-anchor="middle"
              font-family="Arial Black,Arial,sans-serif" font-size="13"
              font-weight="900" fill="#0c5a2e">YOLO</text>
        <text x="48" y="91" text-anchor="middle"
              font-family="Arial Black,Arial,sans-serif" font-size="14"
              font-weight="900" fill="#5bd66c" stroke="#0c2f18"
              stroke-width="1">YOLO</text>`),
    sticker('tendies', 'Tendies', `
        <circle cx="48" cy="48" r="44" fill="#fff2d6"/>
        <path d="M26 38 C28 21 52 16 64 27 C73 35 73 50 63 58
                 L52 66 L43 57 C32 52 25 46 26 38 Z" fill="#e88a2f"
              stroke="#9b4c0a" stroke-width="2"/>
        <path d="M62 55 C72 54 79 60 77 68 C75 76 66 78 60 73
                 L55 68 Z" fill="#f7c97a" stroke="#9b4c0a" stroke-width="2"/>
        <path d="M34 39 C39 31 49 28 56 32" fill="none" stroke="#ffd08a"
              stroke-width="3" stroke-linecap="round"/>
        <text x="48" y="90" text-anchor="middle"
              font-family="Arial Black,Arial,sans-serif" font-size="14"
              font-weight="900" fill="#e84141" stroke="#6b1111"
              stroke-width="1">Tendies</text>`),
    sticker('short', '做空', `
        <circle cx="48" cy="48" r="44" fill="#30122f"/>
        <text x="48" y="31" text-anchor="middle"
              font-family="Arial Black,Arial,sans-serif" font-size="24"
              font-weight="900" fill="#ff71c7" stroke="#76124d"
              stroke-width="2">Short</text>
        <path d="M48 64 V39" stroke="#ff4d4d" stroke-width="7"
              stroke-linecap="round"/>
        <path d="M36 51 L48 37 L60 51" fill="none" stroke="#ff4d4d"
              stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>
        <rect x="55" y="68" width="25" height="4" rx="2" fill="#ffd166"/>
        <circle cx="58" cy="70" r="8" fill="#ffd166"/>
        <circle cx="58" cy="70" r="3" fill="#b37b00"/>
        <rect x="70" y="70" width="3" height="12" fill="#ffd166"/>`),
    sticker('shill', 'SHILL', `
        <circle cx="48" cy="48" r="44" fill="#142d1e"/>
        <path d="M18 44 L40 34 V62 L18 56 Z" fill="#ffd166" stroke="#7d5a00" stroke-width="2"/>
        <path d="M40 38 L68 25 V72 L40 59 Z" fill="#5bd66c" stroke="#1a6f2c" stroke-width="2"/>
        <path d="M68 43 C78 43 83 50 79 57" fill="none" stroke="#ffd166"
              stroke-width="4" stroke-linecap="round"/>
        <text x="48" y="92" text-anchor="middle"
              font-family="Arial Black,Arial,sans-serif" font-size="14"
              font-weight="900" fill="#84f08c" stroke="#0c2f18"
              stroke-width="1">SHILL</text>`),
    sticker('moon', '月亮', `
        <circle cx="48" cy="48" r="44" fill="#eaf2ff"/>
        <path d="M62 14 A35 35 0 1 0 84 58 A29 29 0 1 1 62 14 Z"
              fill="#2f7df6" stroke="#1555c4" stroke-width="2"/>
        <circle cx="39" cy="42" r="19" fill="#3d8cff" opacity=".55"/>`),
    sticker('bull', '牛市', `
        <circle cx="48" cy="48" r="44" fill="#eafaf0"/>
        <path d="M25 42 C14 34 13 24 20 18 C24 29 32 32 39 35 Z"
              fill="#2ea85f" stroke="#0e5c2e" stroke-width="2"/>
        <path d="M71 42 C82 34 83 24 76 18 C72 29 64 32 57 35 Z"
              fill="#2ea85f" stroke="#0e5c2e" stroke-width="2"/>
        <path d="M27 52 C27 34 39 28 48 28 C57 28 69 34 69 52
                 C69 70 58 78 48 78 C38 78 27 70 27 52 Z"
              fill="#39bd6e" stroke="#0e5c2e" stroke-width="2"/>
        <circle cx="39" cy="48" r="3" fill="#0e3b21"/>
        <circle cx="57" cy="48" r="3" fill="#0e3b21"/>
        <path d="M40 65 Q48 71 56 65" fill="none" stroke="#0e3b21"
              stroke-width="3" stroke-linecap="round"/>`),
    sticker('bear', '熊市', `
        <circle cx="48" cy="48" r="44" fill="#fff0f0"/>
        <circle cx="27" cy="29" r="10" fill="#b85c5c" stroke="#6b2222" stroke-width="2"/>
        <circle cx="69" cy="29" r="10" fill="#b85c5c" stroke="#6b2222" stroke-width="2"/>
        <circle cx="48" cy="52" r="28" fill="#cf6a6a" stroke="#6b2222" stroke-width="2"/>
        <circle cx="38" cy="48" r="3" fill="#3b1010"/>
        <circle cx="58" cy="48" r="3" fill="#3b1010"/>
        <ellipse cx="48" cy="58" rx="7" ry="5" fill="#6b2222"/>
        <path d="M40 68 Q48 64 56 68" fill="none" stroke="#3b1010"
              stroke-width="2.5" stroke-linecap="round"/>`),
];

const G = (id: string, label: string, body: string): GlyphIconItem => ({
    id,
    label,
    svg: svgWrap('0 0 24 24', body,
        'fill="none" stroke="currentColor" stroke-width="1.8" '
        + 'stroke-linecap="round" stroke-linejoin="round" '
        + 'aria-hidden="true"'),
});

export const MARKER_ICON_GROUPS: GlyphIconGroup[] = [
    {
        title: '手势和笑脸',
        items: [
            G('thumbUp', '赞', '<path d="M7 10v10H4V10z"/>'
                + '<path d="M7 20h9a2 2 0 0 0 2-1.6l1.2-7A2 2 0 0 0 17.2 9H14l.8-3.2A2.8 2.8 0 0 0 12 2.5L7 9z"/>'),
            G('thumbDown', '踩', '<path d="M17 14V4h3v10z"/>'
                + '<path d="M17 4H8a2 2 0 0 0-2 1.6L4.8 12.6A2 2 0 0 0 6.8 15H10l-.8 3.2A2.8 2.8 0 0 0 12 21.5L17 15z"/>'),
            G('clap', '鼓掌', '<path d="M8 11 5.5 8.5a1.8 1.8 0 0 1 2.6-2.6L11 8.8"/>'
                + '<path d="m10 8 2.5-2.5a1.8 1.8 0 0 1 2.6 2.6L13 10.5"/>'
                + '<path d="m13 10 1.8-1.8a1.8 1.8 0 0 1 2.5 2.5L14 13"/>'
                + '<path d="M8 11 5 15a3 3 0 0 0 4.5 4l6.5-6"/>'),
            G('hand', '手掌', '<path d="M8 13V5a1.5 1.5 0 0 1 3 0v6"/>'
                + '<path d="M11 11V4a1.5 1.5 0 0 1 3 0v7"/>'
                + '<path d="M14 11V6a1.5 1.5 0 0 1 3 0v8"/>'
                + '<path d="M8 13 6 11a1.7 1.7 0 0 0-2.4 2.4l5.6 6A4 4 0 0 0 12 21h3a5 5 0 0 0 5-5v-5"/>'),
            G('person', '人物', '<circle cx="12" cy="7" r="3.2"/>'
                + '<path d="M5 21v-2a7 7 0 0 1 14 0v2"/>'),
            G('smile', '笑脸', '<circle cx="12" cy="12" r="9"/>'
                + '<path d="M8.5 14.5a4.5 4.5 0 0 0 7 0"/>'
                + '<circle cx="9" cy="9.5" r=".8" fill="currentColor" stroke="none"/>'
                + '<circle cx="15" cy="9.5" r=".8" fill="currentColor" stroke="none"/>'),
            G('frown', '难过', '<circle cx="12" cy="12" r="9"/>'
                + '<path d="M8.5 16a4.5 4.5 0 0 1 7 0"/>'
                + '<circle cx="9" cy="9.5" r=".8" fill="currentColor" stroke="none"/>'
                + '<circle cx="15" cy="9.5" r=".8" fill="currentColor" stroke="none"/>'),
            G('neutral', '平静', '<circle cx="12" cy="12" r="9"/>'
                + '<path d="M8.5 15h7"/>'
                + '<circle cx="9" cy="9.5" r=".8" fill="currentColor" stroke="none"/>'
                + '<circle cx="15" cy="9.5" r=".8" fill="currentColor" stroke="none"/>'),
        ],
    },
    {
        title: '符号和旗帜',
        items: [
            G('flag', '旗帜', '<path d="M5 21V4"/><path d="M5 5c4-2 6 2 10 0v8c-4 2-6-2-10 0"/>'),
            G('flagCheck', '完成旗', '<path d="M5 21V4"/>'
                + '<path d="M5 5c4-2 6 2 10 0v9c-4 2-6-2-10 0"/>'
                + '<path d="m9 10 2 2 4-4"/>'),
            G('heart', '爱心', '<path d="M12 20s-7-4.3-7-9.5A4 4 0 0 1 12 7a4 4 0 0 1 7 3.5C19 15.7 12 20 12 20z"/>'),
            G('star', '星标', '<path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3 6.4 20.2 7.5 14 3 9.6l6.2-.9z"/>'),
            G('starOutline', '空心星', '<path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3 6.4 20.2 7.5 14 3 9.6l6.2-.9z"/>'),
            G('check', '对勾', '<path d="m4 12.5 5 5L20 6.5"/>'),
            G('checkBox', '勾选框', '<rect x="4" y="4" width="16" height="16" rx="2"/>'
                + '<path d="m8 12 3 3 5-6"/>'),
            G('close', '叉号', '<path d="M6 6l12 12M18 6 6 18"/>'),
            G('plus', '加号', '<path d="M12 5v14M5 12h14"/>'),
            G('minus', '减号', '<path d="M5 12h14"/>'),
            G('power', '电源', '<path d="M12 3v9"/>'
                + '<path d="M7 6.5a8 8 0 1 0 10 0"/>'),
            G('refresh', '刷新', '<path d="M20 7v5h-5"/>'
                + '<path d="M18.5 12a7 7 0 1 1-2-5"/>'),
            G('target', '目标', '<circle cx="12" cy="12" r="8"/>'
                + '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/>'),
            G('pin', '定位', '<path d="M12 21s7-5.5 7-11a7 7 0 1 0-14 0c0 5.5 7 11 7 11z"/>'
                + '<circle cx="12" cy="10" r="2.5"/>'),
            G('warning', '警告', '<path d="M12 3 2.8 19.5h18.4z"/>'
                + '<path d="M12 9v5"/><circle cx="12" cy="17" r=".8" fill="currentColor" stroke="none"/>'),
            G('info', '信息', '<circle cx="12" cy="12" r="9"/>'
                + '<path d="M12 11v6"/><circle cx="12" cy="7.5" r=".8" fill="currentColor" stroke="none"/>'),
            G('eye', '显示', '<path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6z"/>'
                + '<circle cx="12" cy="12" r="2.6"/>'),
            G('eyeOff', '隐藏', '<path d="M3 3l18 18"/>'
                + '<path d="M10.6 6.2A9.7 9.7 0 0 1 12 6c6 0 9.5 6 9.5 6a17 17 0 0 1-3 3.6"/>'
                + '<path d="M6.2 7.2A16.6 16.6 0 0 0 2.5 12s3.5 6 9.5 6c1.4 0 2.6-.3 3.7-.7"/>'),
        ],
    },
    {
        title: '方向',
        items: [
            G('arrowUp', '向上', '<path d="M12 20V4"/><path d="m6 10 6-6 6 6"/>'),
            G('arrowDown', '向下', '<path d="M12 4v16"/><path d="m6 14 6 6 6-6"/>'),
            G('arrowLeft', '向左', '<path d="M20 12H4"/><path d="m10 6-6 6 6 6"/>'),
            G('arrowRight', '向右', '<path d="M4 12h16"/><path d="m14 6 6 6-6 6"/>'),
            G('arrowUpRight', '右上', '<path d="M6 18 18 6"/><path d="M9 6h9v9"/>'),
            G('arrowDownRight', '右下', '<path d="M6 6l12 12"/><path d="M15 18H6V9"/>'),
            G('triangleUp', '上三角', '<path d="m12 4 9 16H3z" fill="currentColor" stroke="none"/>'),
            G('triangleDown', '下三角', '<path d="m12 20 9-16H3z" fill="currentColor" stroke="none"/>'),
        ],
    },
    {
        title: '自然和货币',
        items: [
            G('moon', '月亮', '<path d="M20 15.5A8.5 8.5 0 0 1 8.5 4 8.5 8.5 0 1 0 20 15.5z"/>'),
            G('sun', '太阳', '<circle cx="12" cy="12" r="4"/>'
                + '<path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5 19 19M19 5l-1.5 1.5M6.5 17.5 5 19"/>'),
            G('cloud', '云', '<path d="M7 18a4 4 0 0 1-.5-8A5.5 5.5 0 0 1 17 9a3.5 3.5 0 0 1 1 6.9"/>'
                + '<path d="M7 18h10"/>'),
            G('leaf', '叶子', '<path d="M20 4C10 4 4 8 4 15a5 5 0 0 0 5 5c7 0 11-6 11-16z"/>'
                + '<path d="M4 20c4-6 8-9 13-11"/>'),
            G('gear', '齿轮', '<circle cx="12" cy="12" r="3"/>'
                + '<path d="M19 12a7 7 0 0 0-.1-1.2l2-1.5-2-3.4-2.3.9a7 7 0 0 0-2-1.2L14.3 3h-4.6l-.3 2.6a7 7 0 0 0-2 1.2l-2.3-.9-2 3.4 2 1.5A7 7 0 0 0 5 12c0 .4 0 .8.1 1.2l-2 1.5 2 3.4 2.3-.9a7 7 0 0 0 2 1.2l.3 2.6h4.6l.3-2.6a7 7 0 0 0 2-1.2l2.3.9 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z"/>'),
            G('bolt', '闪电', '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>'),
            G('fire', '火焰', '<path d="M12 22c4 0 7-2.8 7-7 0-3-2-5.5-4-7-1 3-2.5 4-4 4 0-3-1.5-6-3-8-1 4-3 6.5-3 11 0 4.2 3 7 7 7z"/>'
                + '<path d="M12 22c2 0 3.5-1.5 3.5-3.5 0-1.5-1-2.8-2-3.5-.5 1.5-1.2 2-2 2-.8-1.5-1.5-2.5-1.5-3.5-1 1.5-1.5 3-1.5 5 0 2 1.5 3.5 3.5 3.5z"/>'),
            G('dollar', '美元', '<path d="M12 3v18"/>'
                + '<path d="M16 7c0-2-2-3-4-3s-4 1-4 3 1.5 2.5 4 3 4 1 4 3-2 3-4 3-4-1-4-3"/>'),
            G('euro', '欧元', '<path d="M18 6a7 7 0 1 0 0 12"/>'
                + '<path d="M4 10h10M4 14h10"/>'),
            G('pound', '英镑', '<path d="M17 5c-2-2-6-2-7 1v5c0 4-1 6-3 8h10"/>'
                + '<path d="M7 13h8"/>'),
            G('yen', '日元', '<path d="m6 4 6 8 6-8"/><path d="M12 12v8"/>'
                + '<path d="M6 12h12M6 16h12"/>'),
            G('percent', '百分比', '<path d="M19 5 5 19"/>'
                + '<circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/>'),
        ],
    },
];

const STICKER_MAP = new Map(MARKER_STICKERS.map((item) => [item.id, item]));
const ICON_MAP = new Map<string, GlyphIconItem>();
for (const group of MARKER_ICON_GROUPS) {
    for (const item of group.items) ICON_MAP.set(item.id, item);
}

export function stickerSvg(id: string): string | null {
    return STICKER_MAP.get(id)?.svg || null;
}

export function stickerDataUrl(id: string): string {
    const svg = stickerSvg(id);
    if (!svg) return '';
    return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

export function glyphIconSvg(id: string): string | null {
    return ICON_MAP.get(id)?.svg || null;
}

export function iconKindOfRecord(record: {
    emoji?: string; sticker?: string; glyph?: string;
}): ChartIconKind | null {
    if (record.sticker) return 'sticker';
    if (record.glyph) return 'icon';
    if (record.emoji) return 'emoji';
    return null;
}

export function iconValueOfRecord(record: {
    emoji?: string; sticker?: string; glyph?: string;
}): string {
    if (record.sticker) return record.sticker;
    if (record.glyph) return record.glyph;
    return record.emoji || '';
}

export function iconBaseSize(kind: ChartIconKind): number {
    if (kind === 'sticker') return 64;
    if (kind === 'icon') return 38;
    return 24;
}

export function iconChoiceFields(choice: ChartIconChoice): {
    emoji?: string; sticker?: string; glyph?: string;
} {
    if (choice.kind === 'sticker') return {sticker: choice.value};
    if (choice.kind === 'icon') return {glyph: choice.value};
    return {emoji: choice.value};
}

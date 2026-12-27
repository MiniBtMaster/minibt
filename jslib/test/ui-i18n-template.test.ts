/**
 * Phase 0：UI 词典模板翻译 + 页面词典注册 + skip 容器（i18n 基础层）✓
 */
import { afterEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';
import { setAppLanguage } from '../src/desk/app-language';
import {
    isI18nSkipped, refreshDomLanguage, registerI18nBundle,
    translateTemplate, translateUiText,
} from '../src/desk/ui-i18n';
import { registerUiEnBundle } from '../src/desk/ui-i18n-client';

const disposers: Array<() => void> = [];

afterEach(() => {
    while (disposers.length) {
        try { disposers.pop()!(); } catch { /* ignore */ }
    }
    setAppLanguage('zh');
});

describe('UI i18n：模板翻译（Phase 0）', () => {
    it('支持 {0}/{1} 占位符与英文语序换序，并保留首尾空白', () => {
        installDom();
        disposers.push(registerI18nBundle({
            '已从「{0}」移除 {1}': 'Removed {1} from "{0}"',
            '共 {0} 条，已选 {1} 条': 'Selected {1} of {0} items',
        }));
        setAppLanguage('en');
        expect(translateUiText('已从「自选1」移除 rb2601'))
            .toBe('Removed rb2601 from "自选1"');
        expect(translateUiText('  共 12 条，已选 3 条  '))
            .toBe('  Selected 3 of 12 items  ');
        expect(translateTemplate('已从「自选1」移除 rb2601'))
            .toBe('Removed rb2601 from "自选1"');
        expect(translateTemplate('没有匹配的模板')).toBeNull();
    });

    it('支持 {name} 命名占位符（用户数据原样保留）', () => {
        installDom();
        disposers.push(registerI18nBundle({
            '欢迎回来，{name}': 'Welcome back, {name}',
            '布局「{name}」已保存': 'Layout "{name}" saved',
        }));
        setAppLanguage('en');
        expect(translateUiText('欢迎回来，张三')).toBe('Welcome back, 张三');
        expect(translateUiText('布局「我的布局」已保存'))
            .toBe('Layout "我的布局" saved');
    });

    it('整串锚定：超长文本（>300）和仅部分匹配的句子不翻译', () => {
        installDom();
        disposers.push(registerI18nBundle({
            '共 {0} 条': '{0} items',
        }));
        setAppLanguage('en');
        expect(translateUiText('共 5 条')).toBe('5 items');
        // 前后有多余文字 → 不整串匹配
        expect(translateUiText('提示：共 5 条')).toBe('提示：共 5 条');
        // 超长文本不走模板，避免误伤正文
        const long = `共 ${'x'.repeat(320)} 条`;
        expect(translateUiText(long)).toBe(long);
    });

    it('精确短语优先于模板；zh 模式下模板不改写', () => {
        installDom();
        disposers.push(registerI18nBundle({
            '首页': 'Dashboard',
            '共 {0} 条': '{0} items',
        }));
        setAppLanguage('zh');
        expect(translateUiText('共 5 条')).toBe('共 5 条');
        expect(translateUiText('首页')).toBe('首页');
        setAppLanguage('en');
        // 页面词典覆盖公共 UI_EN（首页 → Dashboard）；注销后恢复 Home
        expect(translateUiText('首页')).toBe('Dashboard');
        disposers.pop()!();
        expect(translateUiText('首页')).toBe('Home');
        // 模板缓存随注销失效
        expect(translateUiText('共 5 条')).toBe('共 5 条');
    });

    it('懒加载 bundle 客户端 registerUiEnBundle 与公共注册表互通（含缓存失效）', () => {
        installDom();
        // 先调一次让模板缓存建立
        disposers.push(registerI18nBundle({ '共 {0} 条': '{0} items' }));
        setAppLanguage('en');
        expect(translateTemplate('共 1 条')).toBe('1 items');
        // 通过轻量客户端再登记一条模板 → 必须能立刻命中（版本号变化使缓存失效）
        disposers.push(registerUiEnBundle({ '已启用 {name}': '{name} enabled' }));
        expect(translateUiText('已启用 自动保存')).toBe('自动保存 enabled');
        // 精确短语同样走页面词典
        expect(translateUiText('保存')).toBe('Save');
    });

    it('data-i18n-skip 容器（含祖先生效）里的文本不被翻译，切回 zh 可还原', () => {
        installDom();
        disposers.push(registerI18nBundle({ '自选分组': 'Watch groups' }));
        setAppLanguage('en');
        // 普通文本节点：en 翻译，zh 还原
        const plain: any = { nodeType: 3, nodeValue: '首页', parentElement: null };
        refreshDomLanguage(plain);
        expect(plain.nodeValue).toBe('Home');
        setAppLanguage('zh');
        refreshDomLanguage(plain);
        expect(plain.nodeValue).toBe('首页');

        // 父元素在 [data-i18n-skip="1"] 容器内（closest 命中）→ 不翻译
        setAppLanguage('en');
        const skippedParent: any = {
            closest: (selector: string) =>
                selector.includes('data-i18n-skip') ? skippedParent : null,
        };
        expect(isI18nSkipped(skippedParent)).toBe(true);
        const inside: any = {
            nodeType: 3, nodeValue: '设置', parentElement: skippedParent,
        };
        refreshDomLanguage(inside);
        expect(inside.nodeValue).toBe('设置');

        // 普通元素（closest 返回 null）→ isI18nSkipped false
        const normal: any = { closest: () => null };
        expect(isI18nSkipped(normal)).toBe(false);
        expect(isI18nSkipped(null)).toBe(false);
    });
});
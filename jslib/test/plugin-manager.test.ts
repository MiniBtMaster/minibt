import { describe, expect, it } from 'vitest';
import {
    hasHighRisk, pluginManagerSummary, pluginRiskLabel,
} from '../src/desk/plugin-manager';

describe('plugin-manager shared helpers', () => {
    const items = [
        { id: 'a', enabled: true, certified: true,
          permission_risks: { network: 'medium' } },
        { id: 'b', enabled: false, certified: false,
          permission_risks: { file: 'high' } },
    ];
    it('formats summary and risk state', () => {
        expect(pluginManagerSummary({ items })).toBe(
            'total=2 enabled=1 certified=1 high_risk=1');
        expect(hasHighRisk(items[0])).toBe(false);
        expect(hasHighRisk(items[1])).toBe(true);
        expect(pluginRiskLabel(items[1])).toBe('file:high');
        expect(pluginRiskLabel({ id: 'c' })).toBe('none');
    });
});

import { pluginActionState } from '../src/desk/plugin-manager';

describe('plugin-manager action state', () => {
    it('derives certify / disable / badge state', () => {
        expect(pluginActionState({
            id: 'a', enabled: true, certified: true,
        })).toEqual({ canCertify: true, canDisable: true, badge: 'certified' });
        expect(pluginActionState({
            id: 'b', enabled: false, certified: false,
        })).toEqual({ canCertify: true, canDisable: false, badge: 'disabled' });
    });
});

import { pluginDetailView } from '../src/desk/plugin-manager';

describe('plugin-manager detail view', () => {
    it('formats detail view fields', () => {
        expect(pluginDetailView({
            id: 'pack.core', type: 'module', version: '1.0.0',
            permission_risks: { network: 'medium' },
            certification_note: 'reviewed',
        })).toEqual({
            id: 'pack.core',
            title: 'pack.core (module v1.0.0)',
            risk: 'network:medium',
            note: 'reviewed',
        });
    });
});

import { renderPluginRows } from '../src/desk/plugin-manager';

describe('plugin-manager row rendering', () => {
    it('renders plugin rows with state and risk', () => {
        const html = renderPluginRows([
            { id: 'pack.core', type: 'module', version: '1.0.0',
              enabled: true, certified: true,
              permission_risks: { network: 'medium' }, certification_note: 'ok' },
        ]);
        expect(html).toContain('data-id="pack.core"');
        expect(html).toContain('<td>certified</td>');
        expect(html).toContain('<td>network:medium</td>');
        expect(html).toContain('<td>ok</td>');
    });
});

import { filterPlugins } from '../src/desk/plugin-manager';

describe('plugin-manager filtering', () => {
    const items = [
        { id: 'pack.core', type: 'module' },
        { id: 'feed.example', type: 'data' },
    ];
    it('filters by id/type/note', () => {
        expect(filterPlugins(items, 'core').map((x) => x.id)).toEqual(['pack.core']);
        expect(filterPlugins(items, 'data').map((x) => x.id)).toEqual(['feed.example']);
        expect(filterPlugins(items, '')).toHaveLength(2);
    });
});

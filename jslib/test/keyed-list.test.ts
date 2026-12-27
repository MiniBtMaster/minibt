import { describe, expect, it } from 'vitest';
import { KeyedList } from '../src/desk/keyed-list';

class FakeNode {
    parentNode: FakeHost | null = null;
    children: FakeNode[] = [];
    text = '';

    get nextSibling(): FakeNode | null {
        const parent = this.parentNode;
        if (!parent) return null;
        const index = parent.children.indexOf(this);
        return index >= 0 ? (parent.children[index + 1] || null) : null;
    }

    remove(): void {
        const parent = this.parentNode;
        if (!parent) return;
        const index = parent.children.indexOf(this);
        if (index >= 0) parent.children.splice(index, 1);
        this.parentNode = null;
    }
}

class FakeHost extends FakeNode {
    set textContent(_value: string) {
        for (const child of this.children) child.parentNode = null;
        this.children = [];
    }

    insertBefore(node: FakeNode, ref: FakeNode | null): FakeNode {
        node.remove();
        const at = ref ? this.children.indexOf(ref) : -1;
        if (at < 0) this.children.push(node);
        else this.children.splice(at, 0, node);
        node.parentNode = this;
        return node;
    }
}

describe('KeyedList (P0-3)', () => {
    it('reuses nodes by key and only moves / removes when needed', () => {
        const host = new FakeHost();
        const header = new FakeNode();
        header.text = 'header';
        host.insertBefore(header, null);
        let created = 0;
        const list = new KeyedList<{ id: string; value: string }>(
            host as any,
            {
                key: (item) => item.id,
                create: () => {
                    created += 1;
                    return new FakeNode() as any;
                },
                update: (node, item) => {
                    (node as any).text = item.value;
                },
            },
        );
        list.sync([
            { id: 'a', value: '1' },
            { id: 'b', value: '2' },
        ]);
        expect(created).toBe(2);
        const first = list.get('a') as any;
        const second = list.get('b') as any;
        expect(host.children.map((n: any) => n.text))
            .toEqual(['header', '1', '2']);

        // 同 key 更新：节点不重建，顺序调整只移动节点
        list.sync([
            { id: 'b', value: '22' },
            { id: 'a', value: '11' },
        ]);
        expect(created).toBe(2);
        expect(list.get('a')).toBe(first);
        expect(list.get('b')).toBe(second);
        expect(host.children.map((n: any) => n.text))
            .toEqual(['header', '22', '11']);

        // 删除消失 key；表头不受影响
        list.sync([{ id: 'a', value: '111' }]);
        expect(list.get('b')).toBeUndefined();
        expect(host.children.map((n: any) => n.text))
            .toEqual(['header', '111']);
    });
});

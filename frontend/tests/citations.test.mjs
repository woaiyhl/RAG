import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import ts from 'typescript';

const source = await readFile(new URL('../src/utils/citations.ts', import.meta.url), 'utf8');
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 } });
const { citationLinks } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`);

test('links only citation numbers provided by this answer', () => {
  const tree = { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', value: '结论[1][2]，未知[99]。' }] }] };
  citationLinks([1, 2])()(tree);
  const children = tree.children[0].children;
  assert.deepEqual(children.filter(node => node.type === 'link').map(node => node.url), ['#citation-1', '#citation-2']);
  assert.equal(children.at(-1).value, '，未知[99]。');
});

test('code, inline code, and existing links keep their original content', () => {
  const tree = { type: 'root', children: [
    { type: 'code', value: 'x = [1]' },
    { type: 'paragraph', children: [
      { type: 'inlineCode', value: '[1]' },
      { type: 'link', url: 'https://example.org', children: [{ type: 'text', value: '[1]' }] },
      { type: 'strong', children: [{ type: 'text', value: '依据[1]' }] },
    ] },
  ] };
  citationLinks([1])()(tree);
  assert.equal(tree.children[0].value, 'x = [1]');
  assert.equal(tree.children[1].children[0].value, '[1]');
  assert.equal(tree.children[1].children[1].children[0].type, 'text');
  assert.equal(tree.children[1].children[2].children[1].url, '#citation-1');
});

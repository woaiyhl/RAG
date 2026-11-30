import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import ts from 'typescript';

const source = await readFile(new URL('../src/utils/sse.ts', import.meta.url), 'utf8');
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 } });
const { consumeSSE } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`);

function stream(text, fragmentSize = 5) {
  const bytes = new TextEncoder().encode(text);
  return new ReadableStream({ start(controller) {
    for (let i = 0; i < bytes.length; i += fragmentSize) controller.enqueue(bytes.slice(i, i + fragmentSize));
    controller.close();
  } });
}

test('fragmented UTF8, CRLF, comments and multiline data are decoded intact', async () => {
  const events = [];
  await consumeSSE(stream(': heartbeat\r\nevent: message\r\ndata: {"answer":\r\ndata: "中文回答"}\r\n\r\ndata: {"done":true}\r\n\r\n', 1), value => events.push(value));
  assert.deepEqual(events, [{ answer: '中文回答' }, { done: true }]);
});

test('final acknowledgement at EOF is processed without a trailing newline', async () => {
  const events = [];
  await consumeSSE(stream('data: {"answer":"回答"}\n\ndata: {"done":true}'), value => events.push(value));
  assert.equal(events.at(-1).done, true);
});

test('partial answer without acknowledgement is a failed stream', async () => {
  await assert.rejects(consumeSSE(stream('data: {"answer":"部分回答"}\n\n'), () => {}), /未收到完成确认/);
});

test('invalid JSON is reported rather than silently discarded', async () => {
  await assert.rejects(consumeSSE(stream('data: {broken}\n\n'), () => {}), /无法解析/);
});

test('consumer exceptions are preserved', async () => {
  const failure = new Error('consumer failed');
  await assert.rejects(consumeSSE(stream('data: {"done":true}\n\n'), () => { throw failure; }), error => error === failure);
});

test('legacy streams allow EOF and standard DONE sentinel is accepted', async () => {
  await consumeSSE(stream('data: {"answer":"旧接口"}\n\n'), () => {}, false);
  await consumeSSE(stream('data: [DONE]\n\n'), () => {});
});

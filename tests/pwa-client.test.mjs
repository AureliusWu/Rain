import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';

const source = await fs.readFile('tools/build/pwa/client.js', 'utf8');
async function client({ active = true, updateFails = true, ready = true } = {}) {
  const nodes = new Map();
  const node = id => {
    if (!nodes.has(id)) nodes.set(id, { hidden: true, disabled: false, textContent: '', value: '', dataset: {}, addEventListener() {} });
    return nodes.get(id);
  };
  const location = { href: 'https://games.test/Rain/index.html' };
  const worker = { scriptURL: 'https://games.test/Rain/service-worker.js', postMessage(message, [port]) {
    queueMicrotask(() => port.other.onmessage?.({ data: { ready, revision: 'verified-old', completedFiles: 2, totalFiles: 2, verifiedBytes: 19, totalBytes: 19 } }));
  } };
  let queries = 0;
  const registration = { scope: 'https://games.test/Rain/', active: active ? worker : null, addEventListener() {}, async update() { if (updateFails) throw Error('offline'); } };
  const window = { addEventListener() {}, setTimeout() {} };
  class Channel {
    constructor() { this.port1 = { close() {} }; this.port2 = { other: this.port1 }; queries++; }
  }
  vm.runInNewContext(source, {
    document: { hidden: true, getElementById: node }, window, location, URL, MessageChannel: Channel,
    navigator: { serviceWorker: { addEventListener() {}, register: async () => registration } },
  });
  for (let i = 0; i < 10; i++) await new Promise(resolve => setImmediate(resolve));
  return { window, nodes, queries };
}

test('offline update checks do not hide an already verified complete installed build', async () => {
  const result = await client();
  assert.equal(result.queries, 1);
  assert.equal(result.window.rainOfflineReady, true);
  assert.equal(result.window.rainOfflineRevision, 'verified-old');
  assert.match(result.nodes.get('offlineStatus').textContent, /完整内容已保存/);
  assert.equal(result.nodes.get('retryOffline').hidden, true);
});

test('a failed update with no active worker still exposes the retry action', async () => {
  const result = await client({ active: false });
  assert.equal(result.queries, 0);
  assert.notEqual(result.window.rainOfflineReady, true);
  assert.match(result.nodes.get('offlineStatus').textContent, /未完成/);
  assert.equal(result.nodes.get('retryOffline').hidden, false);
});

test('an incomplete active cache is never advertised as ready after an offline update failure', async () => {
  const result = await client({ ready: false });
  assert.equal(result.window.rainOfflineReady, false);
  assert.doesNotMatch(result.nodes.get('offlineStatus').textContent, /完整内容已保存/);
});

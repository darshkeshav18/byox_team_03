import { afterEach, describe, expect, it, vi } from 'vitest';
import { startChatIndexCatchUp } from '../chatIndex.js';

function setup() {
  vi.useFakeTimers();
  const tab = new EventTarget();
  tab.hidden = false;
  const browser = new EventTarget();
  browser.setTimeout = setTimeout;
  browser.clearTimeout = clearTimeout;
  const network = { onLine: true };
  vi.stubGlobal('document', tab);
  vi.stubGlobal('window', browser);
  vi.stubGlobal('navigator', network);
  return { tab, browser, network };
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('automatic chat index catch-up', () => {
  it('drains pending batches, then checks for updates only while visible and online', async () => {
    const { tab, browser, network } = setup();
    const run = vi.fn()
      .mockResolvedValueOnce({ pending: true })
      .mockResolvedValue({ pending: false });
    const stop = startChatIndexCatchUp(run);
    await vi.advanceTimersByTimeAsync(0);
    expect(run).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(500);
    expect(run).toHaveBeenCalledTimes(2);
    tab.hidden = true;
    tab.dispatchEvent(new Event('visibilitychange'));
    await vi.advanceTimersByTimeAsync(60_000);
    expect(run).toHaveBeenCalledTimes(2);
    tab.hidden = false;
    network.onLine = false;
    tab.dispatchEvent(new Event('visibilitychange'));
    await vi.advanceTimersByTimeAsync(0);
    expect(run).toHaveBeenCalledTimes(2);
    network.onLine = true;
    browser.dispatchEvent(new Event('online'));
    await vi.advanceTimersByTimeAsync(0);
    expect(run).toHaveBeenCalledTimes(3);
    stop();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(run).toHaveBeenCalledTimes(3);
  });

  it('aborts an in-flight request when consent or the session is cleared', async () => {
    const { tab } = setup();
    const run = vi.fn().mockImplementation((signal) => new Promise((resolve, reject) => {
      signal.addEventListener('abort', () => reject(new Error('aborted')), { once: true });
    }));
    const stop = startChatIndexCatchUp(run);
    await vi.advanceTimersByTimeAsync(0);
    tab.dispatchEvent(new Event('visibilitychange'));
    await vi.advanceTimersByTimeAsync(0);
    expect(run).toHaveBeenCalledTimes(1);
    stop();
    expect(run.mock.calls[0][0].aborted).toBe(true);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(run).toHaveBeenCalledTimes(1);
  });

  it('stops retrying when the server rejects consent', async () => {
    const { browser } = setup();
    const run = vi.fn().mockRejectedValue({ status: 403 });
    const stop = startChatIndexCatchUp(run);
    await vi.advanceTimersByTimeAsync(0);
    browser.dispatchEvent(new Event('online'));
    await vi.advanceTimersByTimeAsync(60_000);
    expect(run).toHaveBeenCalledTimes(1);
    stop();
  });
});

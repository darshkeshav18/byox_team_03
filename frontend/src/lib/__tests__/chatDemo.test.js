import { afterEach, describe, expect, it, vi } from 'vitest';
import { requestChat } from '../api.js';
import { hasChatCapability, redactChatText } from '../chatClient.js';

afterEach(() => vi.unstubAllGlobals());

describe('admin chat demo', () => {
  it('fails closed for guests, non-admins, and stale sessions', () => {
    expect(hasChatCapability({ loggedIn: true, isGuest: true }, 'a', 'a')).toBe(false);
    expect(hasChatCapability({ loggedIn: true }, 'a', null)).toBe(false);
    expect(hasChatCapability({ loggedIn: true }, 'a', 'b')).toBe(false);
    expect(hasChatCapability({ loggedIn: true }, 'a', 'a')).toBe(true);
  });

  it('redacts private identifiers before dispatch', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ reply: 'Example', toolsUsed: [] }),
    });
    vi.stubGlobal('fetch', fetchMock);
    const message = redactChatText('My account 1234567890 and email test@example.test');
    await requestChat('demo-token', message, []);
    const [path, request] = fetchMock.mock.calls[0];
    expect(path).toBe('/api/chat');
    expect(request.headers.Authorization).toBe('Bearer demo-token');
    expect(request.body).not.toMatch(/1234567890|test@example/);
    expect(request.signal).toBeInstanceOf(AbortSignal);
  });
});

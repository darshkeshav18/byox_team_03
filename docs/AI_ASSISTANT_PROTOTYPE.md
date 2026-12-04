# AI Assistant Frontend Prototype (`chatbot-ui-prototype`)

## Overview
The **AI Assistant** screen (`frontend/src/components/ChatTab.jsx`) is a **frontend-only UI prototype** built on the `chatbot-ui-prototype` branch to preview the upcoming conversational assistant without modifying the FastAPI backend, database schema, environment variables, Android WebView bridge, or APK build configuration.

- **Zero backend / network calls:** Every user prompt awaits a ~1 second local delay (`CHAT_RESPONSE_DELAY_MS = 1000`) and returns the fixed constant `PLACEHOLDER_CHAT_REPLY` from `frontend/src/lib/chatClient.js`.
- **Session-only memory:** Conversation messages live purely in React state inside `App.jsx` so switching tabs preserves the chat within the current session while logging out or resetting data clears it. Nothing is written to `localStorage`.
- **Guest Mode protection:** Guest users see a clean `"Sign in to use the AI Assistant"` card (`#chat-guest-card`) with a button linking directly to the existing authentication screen (`AuthScreen`), while keeping the tab discoverable in navigation.

## Navigation & Walkthrough Tour Adjustments
- **Mobile bottom bar (`MobileNavBar.jsx`):** Replaced `#mob-nav-settings` with `#mob-nav-chat` (**AI Assistant**) using the shared `MwLogoIcon` badge, keeping four balanced items (`Dashboard`, `Ledger`, `Analytics`, `AI Assistant`).
- **Mobile hamburger drawer & desktop sidebar (`Sidebar.jsx`):** Kept `#nav-settings` intact and added `#nav-chat` directly above it (all 8 existing sidebar links remain intact). `MobileHeader.jsx` initials (`#mobile-avatar-initials`) continue opening Settings.
- **Walkthrough Tour (`TourTooltip.jsx` / `SettingsTab.jsx`):** Tour Step 9 already targets `tab: 'settings'` (`#tab-settings` inside `SettingsTab.jsx`) rather than the mobile bottom bar selector, so no tour step code changes were required; selecting `Settings` from the hamburger menu continues opening `#tab-settings` cleanly.

## Replacing `chatClient.js` with the Real Chatbot Later
All message dispatch is isolated behind one async contract in `frontend/src/lib/chatClient.js`:

```js
export async function sendChatMessage(message, history = [], delayMs = CHAT_RESPONSE_DELAY_MS)
```

- Inputs and outputs already use `{ role: 'user' | 'assistant', content: string }` shapes (`MAX_CHAT_CHARS = 500`, `validateChatInput`, `clampChatDraft`).
- When the FastAPI `POST /api/chat` endpoint is ready, replace the `setTimeout` stub inside `sendChatMessage` with an authenticated `fetch('/api/chat', ...)` call passing `{ message, history }` and the stored Bearer JWT token from `frontend/src/lib/api.js`, returning `{ role: 'assistant', content: data.reply }` — no changes to `ChatTab.jsx` or `App.jsx` state wiring are required.

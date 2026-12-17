/**
 * Feature-detected wrapper around window.AndroidBridge and window.forceReloadDashboard.
 * Preserves the exact method names and signatures expected by MainActivity.kt.
 */

function getBridge() {
  if (typeof window !== 'undefined' && window.AndroidBridge) {
    return window.AndroidBridge;
  }
  return null;
}

export function isAndroidWebView() {
  return Boolean(getBridge());
}

/**
 * Notify Kotlin host of authenticated session token (JWT).
 * Signature unchanged: AndroidBridge.onLoginSuccess(String)
 */
export function notifyLoginSuccess(token) {
  const bridge = getBridge();
  if (bridge && typeof bridge.onLoginSuccess === 'function' && token) {
    bridge.onLoginSuccess(String(token));
    return true;
  }
  return false;
}

/**
 * Notify Kotlin host that the user logged out.
 * Signature unchanged: AndroidBridge.onLogout()
 */
export function notifyLogout() {
  const bridge = getBridge();
  if (bridge && typeof bridge.onLogout === 'function') {
    bridge.onLogout();
    return true;
  }
  return false;
}

/**
 * Sync monthly savings threshold & alert phone number to Android SharedPreferences.
 * Signature unchanged: AndroidBridge.updateSavingsThreshold(int, int, String)
 */
export function syncSavingsThresholdToAndroid(income, savingsTarget, phoneNumber = '') {
  const bridge = getBridge();
  if (bridge && typeof bridge.updateSavingsThreshold === 'function') {
    bridge.updateSavingsThreshold(
      Math.round(Number(income) || 0),
      Math.round(Number(savingsTarget) || 0),
      String(phoneNumber || ''),
    );
    return true;
  }
  return false;
}

/**
 * Trigger a native Android system heads-up notification.
 * Signature unchanged: AndroidBridge.triggerSystemNotification(String, String)
 */
export function triggerSystemNotification(title, message) {
  const bridge = getBridge();
  if (bridge && typeof bridge.triggerSystemNotification === 'function') {
    bridge.triggerSystemNotification(String(title), String(message));
    return true;
  }
  return false;
}

/**
 * Register global window.forceReloadDashboard() invoked by MainActivity.kt
 * when SyncWorker broadcasts com.moneywise.ACTION_RELOAD_DASHBOARD.
 */
export function registerForceReloadHandler(callback) {
  if (typeof window === 'undefined') return () => {};
  const handler = () => {
    if (typeof callback === 'function') {
      callback();
    }
  };
  window.forceReloadDashboard = handler;
  return () => {
    if (window.forceReloadDashboard === handler) {
      delete window.forceReloadDashboard;
    }
  };
}

/**
 * Returns true when running inside the Android APK WebView with native voice bridge.
 */
export function hasNativeVoiceInput() {
  const bridge = getBridge();
  return Boolean(bridge && typeof bridge.startVoiceRecognition === 'function');
}

/**
 * Launch native Android speech recognizer via AndroidBridge.startVoiceRecognition(lang).
 * Delivers recognized phrase or error to `onResult({ transcript, error })`.
 */
export function startNativeVoiceInput(onResult, lang = 'en-IN') {
  const bridge = getBridge();
  if (!bridge || typeof bridge.startVoiceRecognition !== 'function' || typeof window === 'undefined') {
    return false;
  }
  window.__moneywiseOnNativeSpeech = (transcript = '', error = '') => {
    if (typeof onResult === 'function') {
      onResult({
        transcript: typeof transcript === 'string' ? transcript : '',
        error: typeof error === 'string' ? error : '',
      });
    }
  };
  try {
    bridge.startVoiceRecognition(String(lang || 'en-IN'));
    return true;
  } catch (err) {
    if (typeof onResult === 'function') {
      onResult({ transcript: '', error: err?.message || 'Native speech unavailable' });
    }
    return false;
  }
}

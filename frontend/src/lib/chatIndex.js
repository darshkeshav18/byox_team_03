/** Run at most one consent-bound reconciliation request at a time. */
export function startChatIndexCatchUp(runBatch) {
  let timer;
  let active;
  let stopped = false;

  const ready = () => !document.hidden && navigator.onLine !== false;
  const clearTimer = () => window.clearTimeout(timer);

  const schedule = (delay) => {
    clearTimer();
    if (!stopped && ready()) timer = window.setTimeout(tick, delay);
  };

  const tick = async () => {
    if (stopped || active || !ready()) return;
    const controller = new AbortController();
    active = controller;
    const timeout = window.setTimeout(() => controller.abort(), 10_000);
    let delay = 60_000;
    try {
      const result = await runBatch(controller.signal);
      if (result.pending) delay = 500;
    } catch (error) {
      if (error.status === 401 || error.status === 403) stop();
    } finally {
      window.clearTimeout(timeout);
      active = undefined;
      schedule(delay);
    }
  };

  const wake = () => {
    if (!active) schedule(0);
  };

  function stop() {
    stopped = true;
    clearTimer();
    active?.abort();
    document.removeEventListener('visibilitychange', wake);
    window.removeEventListener('online', wake);
  }

  document.addEventListener('visibilitychange', wake);
  window.addEventListener('online', wake);
  wake();
  return stop;
}

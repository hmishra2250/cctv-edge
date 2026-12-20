/** Poll while visible, abort on hide and refresh immediately after returning. */
export function visiblePoll(refresh: (signal: AbortSignal) => Promise<unknown>, interval?: number) {
  let disposed = false;
  let hidden = document.hidden;
  let request: AbortController | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const clear = () => {
    clearTimeout(timer);
    timer = undefined;
    request?.abort();
    request = undefined;
  };
  const run = () => {
    if (disposed || document.hidden || request) return;
    const controller = new AbortController();
    request = controller;
    void Promise.resolve().then(() => {
      if (!controller.signal.aborted) return refresh(controller.signal);
    }).catch(() => undefined).finally(() => {
      // An aborted request may settle after a newer visibility cycle starts.
      if (request !== controller) return;
      request = undefined;
      if (!disposed && !document.hidden && interval !== undefined) timer = setTimeout(run, interval);
    });
  };
  const visibility = () => {
    if (hidden === document.hidden) return;
    hidden = document.hidden;
    clear();
    if (!hidden) run();
  };
  document.addEventListener("visibilitychange", visibility);
  run();
  return () => {
    disposed = true;
    clear();
    document.removeEventListener("visibilitychange", visibility);
  };
}

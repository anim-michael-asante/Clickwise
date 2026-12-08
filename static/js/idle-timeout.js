(() => {
  const logoutForm = document.querySelector('[data-session-logout]');
  const timeoutSeconds = Number(document.body.dataset.idleTimeoutSeconds || 900);

  if (!logoutForm || !Number.isFinite(timeoutSeconds) || timeoutSeconds <= 0) {
    return;
  }

  const timeoutMs = timeoutSeconds * 1000;
  const activityChannel = 'BroadcastChannel' in window
    ? new BroadcastChannel('clickwise-session-activity')
    : null;
  let lastActivity = Date.now();
  let lastBroadcast = 0;
  let timeoutHandle;
  let loggingOut = false;

  function signOutForInactivity() {
    if (loggingOut) return;
    loggingOut = true;

    const timeoutField = document.createElement('input');
    timeoutField.type = 'hidden';
    timeoutField.name = 'session_timeout';
    timeoutField.value = '1';
    logoutForm.append(timeoutField);
    HTMLFormElement.prototype.submit.call(logoutForm);
  }

  function scheduleTimeout() {
    window.clearTimeout(timeoutHandle);
    const remaining = timeoutMs - (Date.now() - lastActivity);
    timeoutHandle = window.setTimeout(
      signOutForInactivity,
      Math.max(0, remaining),
    );
  }

  function recordActivity(shareAcrossTabs = true) {
    const now = Date.now();
    if (now - lastActivity >= timeoutMs) {
      signOutForInactivity();
      return;
    }

    lastActivity = now;
    scheduleTimeout();

    if (shareAcrossTabs && activityChannel && now - lastBroadcast >= 1000) {
      lastBroadcast = now;
      activityChannel.postMessage({ type: 'activity', at: now });
    }
  }

  if (activityChannel) {
    activityChannel.addEventListener('message', (event) => {
      const activityTime = event.data?.at;
      if (
        event.data?.type === 'activity'
        && Number.isFinite(activityTime)
        && activityTime <= Date.now()
        && Date.now() - activityTime < timeoutMs
      ) {
        lastActivity = Math.max(lastActivity, activityTime);
        scheduleTimeout();
      }
    });
  }

  for (const eventName of ['pointerdown', 'pointermove', 'keydown', 'scroll', 'touchstart']) {
    document.addEventListener(eventName, () => recordActivity(), { passive: true });
  }

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') recordActivity();
  });

  scheduleTimeout();
})();

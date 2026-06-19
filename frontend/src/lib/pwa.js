/**
 * Handles PWA capabilities: Install prompts and Web Push Notifications.
 */

let deferredPrompt = null;

window.addEventListener('beforeinstallprompt', (e) => {
  // Prevent the mini-infobar from appearing on mobile
  e.preventDefault();
  // Stash the event so it can be triggered later.
  deferredPrompt = e;
});

export const pwa = {
  /**
   * Checks if the install prompt is available to show.
   */
  canInstall: () => {
    return !!deferredPrompt;
  },

  /**
   * Triggers the native install prompt.
   * Returns a promise resolving to true if accepted, false otherwise.
   */
  promptInstall: async () => {
    if (!deferredPrompt) {
      console.warn('Install prompt not available (already installed or not supported).');
      return false;
    }
    
    // Show the install prompt
    deferredPrompt.prompt();
    
    // Wait for the user to respond to the prompt
    const { outcome } = await deferredPrompt.userChoice;
    
    // We've used the prompt, and can't use it again, throw it away
    deferredPrompt = null;
    
    return outcome === 'accepted';
  },

  /**
   * Request push notification permission and return a subscription object if granted.
   */
  subscribeToPush: async () => {
    if (!('serviceWorker' in navigator) || !('PushManager' in window)) {
      console.warn('Push messaging is not supported');
      return null;
    }

    const permission = await Notification.requestPermission();
    if (permission !== 'granted') {
      console.warn('Push permission denied');
      return null;
    }

    try {
      const registration = await navigator.serviceWorker.ready;
      
      // Dummy public VAPID key for demonstration
      const applicationServerKey = "BEl62iUYgUivxIkv69yViEuiBIa-Ib9-SkvMeAtA3LFgDzkrxZJjSgSnfckjBJuBkr3qBUYIHBQFLXYp5Nksh8U";
      
      const subscription = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey
      });
      
      console.log('Push Subscription successful:', JSON.stringify(subscription));
      return subscription;
    } catch (err) {
      console.error('Failed to subscribe to push:', err);
      return null;
    }
  }
};

// ─── Post-scan install banner trigger ────────────────────────────────────────
// The install banner should only appear after the patient completes their
// first scan — not on first visit. This is the natural "I want this again" moment.
const FIRST_SCAN_KEY = 'prescriptiq_first_scan_done';

let installBannerCallback = null;

/**
 * Register a callback that fires when the install banner should show.
 * Called by InstallBanner component on mount.
 */
export function onInstallBannerReady(cb) {
  installBannerCallback = cb;
}

/**
 * Call this after the patient's first successful scan completes.
 * Triggers the install banner if the PWA hasn't been installed yet.
 */
export function notifyFirstScanComplete() {
  const alreadyDone = localStorage.getItem(FIRST_SCAN_KEY);
  if (alreadyDone) return;
  localStorage.setItem(FIRST_SCAN_KEY, '1');

  // Show install banner if prompt is available
  if (deferredPrompt && installBannerCallback) {
    installBannerCallback();
  }
}

export function hasCompletedFirstScan() {
  return !!localStorage.getItem(FIRST_SCAN_KEY);
}

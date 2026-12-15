import {
  sendNotification as tauriNotify,
  isPermissionGranted,
  requestPermission,
} from "@tauri-apps/plugin-notification";

export async function notify(title: string, body: string) {
  try {
    let granted = await isPermissionGranted();
    if (!granted) {
      const permission = await requestPermission();
      granted = permission === "granted";
    }
    if (granted) {
      tauriNotify({ title, body });
    }
  } catch {
    // The screens also run from the local copier, where the desktop bridge is absent.
  }
}

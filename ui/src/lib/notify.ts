import {
  sendNotification as tauriNotify,
  isPermissionGranted,
  requestPermission,
} from "@tauri-apps/plugin-notification";

export async function notify(title: string, body: string) {
  let granted = await isPermissionGranted();
  if (!granted) {
    const permission = await requestPermission();
    granted = permission === "granted";
  }
  if (granted) {
    tauriNotify({ title, body });
  }
}

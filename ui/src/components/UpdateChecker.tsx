import { useEffect } from "react";
import { check } from "@tauri-apps/plugin-updater";
import { relaunch } from "@tauri-apps/plugin-process";
import { toast } from "sonner";

export function UpdateChecker() {
  useEffect(() => {
    async function checkForUpdate() {
      try {
        const update = await check();
        if (!update?.available) return;

        toast.info(`Update v${update.version} available`, {
          description: update.body ?? "A new version is ready to install.",
          action: {
            label: "Install & Restart",
            onClick: async () => {
              toast.loading("Downloading update…", { id: "update" });
              await update.downloadAndInstall();
              toast.success("Update installed — restarting…", { id: "update" });
              await relaunch();
            },
          },
          duration: 30_000,
        });
      } catch {
        // Silently ignore — updater endpoint may not be configured yet
      }
    }
    const t = setTimeout(checkForUpdate, 3000);
    return () => clearTimeout(t);
  }, []);

  return null;
}

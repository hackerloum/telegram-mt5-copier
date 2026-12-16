import { useEffect, useState } from "react";
import {
  useExportCSV,
  useVPSScript,
  useUpdateStatus,
  useApplyUpdate,
  usePostponeUpdate,
  useForceUpdateCheck,
  useSettings,
  useSaveSettings,
} from "@/api/queries";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Download, Server } from "lucide-react";
import { toast } from "sonner";

export default function Tools() {
  const exportCSV = useExportCSV();
  const vpsScript = useVPSScript();
  const { data: update } = useUpdateStatus();
  const applyUpdate = useApplyUpdate();
  const postpone = usePostponeUpdate();
  const forceCheck = useForceUpdateCheck();
  const { data: settings } = useSettings();
  const saveSettings = useSaveSettings();
  const [result, setResult] = useState("");
  const [autoUpdate, setAutoUpdate] = useState(true);

  useEffect(() => {
    if (!settings) return;
    const value = (settings as Record<string, unknown>).auto_update_enabled;
    setAutoUpdate(value === undefined ? true : Boolean(value));
  }, [settings]);

  function toggleAutoUpdate(next: boolean) {
    setAutoUpdate(next);
    saveSettings.mutate(
      { auto_update_enabled: next },
      {
        onSuccess: () =>
          toast.success(next ? "Automatic updates on" : "Automatic updates off"),
        onError: () => {
          setAutoUpdate(!next);
          toast.error("Could not save automatic update setting");
        },
      }
    );
  }

  const auto = update?.auto;
  const showNotes = Boolean(update?.update_available || auto?.pending);

  return (
    <div className="space-y-5 max-w-xl">
      <h1 className="text-lg font-semibold text-foreground">Tools</h1>

      <Card className="bg-card border-border">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">App Update</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-sm text-muted-foreground">
            This version: {update?.current || "…"}. Latest on GitHub: {update?.latest || "…"}.
            Update now replaces the copier and the screens, and keeps your Telegram login, settings, and trade history.
            Open positions stay in MetaTrader; management resumes after restart.
          </p>

          <div className="flex items-center justify-between gap-3 rounded-md border border-border px-3 py-2">
            <div>
              <p className="text-sm text-foreground">Automatic updates</p>
              <p className="text-xs text-muted-foreground">
                Checks about every 30 minutes. When a version is ready, waits 5 minutes then installs unless you press Not now.
              </p>
            </div>
            <Switch checked={autoUpdate} onCheckedChange={toggleAutoUpdate} />
          </div>

          {auto?.pending && (
            <p className="text-sm text-foreground">
              Auto-install in {Math.max(0, auto.seconds_remaining)}s
              {auto.target_version ? ` (to ${auto.target_version})` : ""}.
            </p>
          )}

          {showNotes && (
            <div className="rounded-md border border-border bg-muted/30 px-3 py-2 space-y-2">
              <p className="text-sm font-medium text-foreground">
                What is in {update?.latest || auto?.target_version || "this update"}
              </p>
              {((auto?.changes?.length ? auto.changes : update?.changes) || []).length > 0 ? (
                <div className="space-y-3">
                  {((auto?.changes?.length ? auto.changes : update?.changes) || []).map((section) => (
                    <div key={section.version} className="space-y-1">
                      <ul className="list-disc pl-4 space-y-1">
                        {(section.notes.length > 0
                          ? section.notes
                          : ["No notes listed for this version."]
                        ).map((note) => (
                          <li key={note} className="text-sm text-foreground">
                            {note}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-sm text-muted-foreground">
                  Update notes could not be loaded. You can still install the update.
                </p>
              )}
            </div>
          )}
          {(auto?.error || update?.error) && (
            <p className="text-xs text-destructive">{auto?.error || update?.error}</p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={forceCheck.isPending}
              onClick={() => forceCheck.mutate()}
            >
              {forceCheck.isPending ? "Checking…" : "Check for update"}
            </Button>
            {auto?.pending && (
              <Button
                size="sm"
                variant="outline"
                disabled={postpone.isPending || applyUpdate.isPending}
                onClick={() => postpone.mutate()}
              >
                Not now
              </Button>
            )}
            <Button
              size="sm"
              disabled={!update?.update_available || applyUpdate.isPending || auto?.applying}
              onClick={() => applyUpdate.mutate()}
            >
              {applyUpdate.isPending || auto?.applying ? "Updating…" : "Update now"}
            </Button>
          </div>
        </CardContent>
      </Card>

      <Card className="bg-card border-border">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Export Data</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-sm text-muted-foreground">
            Export all signals and trade history to CSV files in the exports folder.
          </p>
          <Button
            size="sm"
            variant="outline"
            disabled={exportCSV.isPending}
            onClick={() =>
              exportCSV.mutate(undefined, {
                onSuccess: (d: unknown) => {
                  const data = d as { signals_path: string; trades_path: string };
                  setResult(`Signals: ${data.signals_path}\nTrades: ${data.trades_path}`);
                },
              })
            }
          >
            <Download size={13} className="mr-1.5" />
            {exportCSV.isPending ? "Exporting…" : "Export CSV"}
          </Button>
        </CardContent>
      </Card>

      <Card className="bg-card border-border">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">VPS Startup Script</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-sm text-muted-foreground">
            After Windows logs in, start MetaTrader 5 and then this app. Leave the VPS signed in. Disconnect Remote Desktop instead of signing out.
          </p>
          <Button
            size="sm"
            variant="outline"
            disabled={vpsScript.isPending}
            onClick={() =>
              vpsScript.mutate(undefined, {
                onSuccess: (d: unknown) => {
                  const data = d as { path: string };
                  setResult(`Script created: ${data.path}`);
                },
              })
            }
          >
            <Server size={13} className="mr-1.5" />
            {vpsScript.isPending ? "Creating…" : "Create VPS Script"}
          </Button>
        </CardContent>
      </Card>

      {result && (
        <Card className="bg-card border-border">
          <CardContent className="pt-4">
            <pre className="text-xs text-muted-foreground whitespace-pre-wrap font-mono">{result}</pre>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

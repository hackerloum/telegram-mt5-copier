import { useState } from "react";
import { useExportCSV, useVPSScript, useUpdateStatus, useApplyUpdate } from "@/api/queries";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Download, Server } from "lucide-react";

export default function Tools() {
  const exportCSV = useExportCSV();
  const vpsScript = useVPSScript();
  const { data: update, refetch, isFetching } = useUpdateStatus();
  const applyUpdate = useApplyUpdate();
  const [result, setResult] = useState("");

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
          </p>
          {update?.update_available && (
            <div className="rounded-md border border-border bg-muted/30 px-3 py-2 space-y-2">
              <p className="text-sm font-medium text-foreground">
                What is in {update.latest || "this update"}
              </p>
              {update.changes && update.changes.length > 0 ? (
                <div className="space-y-3">
                  {update.changes.map((section) => (
                    <div key={section.version} className="space-y-1">
                      {update.changes!.length > 1 && (
                        <p className="text-xs font-medium text-muted-foreground">
                          Version {section.version}
                        </p>
                      )}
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
          {update?.error && <p className="text-xs text-destructive">{update.error}</p>}
          <div className="flex gap-2">
            <Button size="sm" variant="outline" disabled={isFetching} onClick={() => refetch()}>
              {isFetching ? "Checking…" : "Check for update"}
            </Button>
            <Button
              size="sm"
              disabled={!update?.update_available || applyUpdate.isPending}
              onClick={() => applyUpdate.mutate()}
            >
              {applyUpdate.isPending ? "Updating…" : "Update now"}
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

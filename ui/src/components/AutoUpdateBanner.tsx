import { useApplyUpdate, usePostponeUpdate, useUpdateStatus } from "@/api/queries";
import { Button } from "@/components/ui/button";

function formatRemaining(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

export function AutoUpdateBanner() {
  const { data: update } = useUpdateStatus();
  const applyUpdate = useApplyUpdate();
  const postpone = usePostponeUpdate();
  const auto = update?.auto;
  if (!auto?.pending && !auto?.applying) return null;

  const changes = (auto.changes?.length ? auto.changes : update?.changes) || [];
  const version = auto.target_version || update?.latest || "new version";

  return (
    <div className="border-b border-primary/40 bg-primary/10 px-6 py-3 shrink-0">
      <div className="flex flex-col gap-3 max-w-3xl">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <p className="text-sm font-medium text-foreground">
              {auto.applying
                ? `Installing ${version}…`
                : `Update ${version} available — installs in ${formatRemaining(auto.seconds_remaining)}`}
            </p>
            <p className="text-xs text-muted-foreground">
              Open positions stay in MetaTrader. Trade management resumes after restart.
              Not now waits until the next background check (~30 minutes).
            </p>
          </div>
          <div className="flex gap-2 shrink-0">
            <Button
              size="sm"
              variant="outline"
              disabled={auto.applying || postpone.isPending || applyUpdate.isPending}
              onClick={() => postpone.mutate()}
            >
              Not now
            </Button>
            <Button
              size="sm"
              disabled={auto.applying || applyUpdate.isPending}
              onClick={() => applyUpdate.mutate()}
            >
              {applyUpdate.isPending || auto.applying ? "Updating…" : "Update now"}
            </Button>
          </div>
        </div>
        {changes.length > 0 && (
          <div className="rounded-md border border-border/60 bg-background/40 px-3 py-2 space-y-2">
            {changes.map((section) => (
              <div key={section.version} className="space-y-1">
                {changes.length > 1 && (
                  <p className="text-xs font-medium text-muted-foreground">
                    Version {section.version}
                  </p>
                )}
                <ul className="list-disc pl-4 space-y-0.5">
                  {(section.notes.length > 0
                    ? section.notes
                    : ["No notes listed for this version."]
                  ).map((note) => (
                    <li key={note} className="text-xs text-foreground">
                      {note}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
        {auto.error && <p className="text-xs text-destructive">{auto.error}</p>}
      </div>
    </div>
  );
}

import { useState, useEffect } from "react";
import { usePending, useCancelPending, useSettings } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { X } from "lucide-react";

type PendingRow = {
  id: number;
  created_at: string;
  telegram_channel: string | null;
  parsed_signal: string | null;
  validation_result: string | null;
  error_reason: string | null;
};

function useNow(intervalMs = 1000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return now;
}

function ExpiryCountdown({
  createdAt,
  expiryMinutes,
  now,
}: {
  createdAt: string;
  expiryMinutes: number;
  now: number;
}) {
  const created = new Date(createdAt.replace(" ", "T")).getTime();
  const expiresAt = created + expiryMinutes * 60 * 1000;
  const remaining = expiresAt - now;

  if (remaining <= 0) {
    return <span className="text-red-400 text-xs font-mono font-semibold">Expired</span>;
  }

  const mins = Math.floor(remaining / 60000);
  const secs = Math.floor((remaining % 60000) / 1000);
  const color =
    remaining < 5 * 60 * 1000
      ? "text-red-400"
      : remaining < 15 * 60 * 1000
      ? "text-yellow-400"
      : "text-green-400";

  return (
    <span className={`${color} text-xs font-mono tabular-nums`}>
      {mins}:{secs.toString().padStart(2, "0")}
    </span>
  );
}

export default function PendingSignals() {
  const { data: pending = [] } = usePending();
  const { data: settings } = useSettings();
  const cancel = useCancelPending();
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const now = useNow(1000);

  const expiryMinutes = Number(settings?.pending_expiry_minutes ?? 240);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-foreground">Pending Signals</h1>
        <Button
          variant="outline"
          size="sm"
          className="border-destructive text-destructive hover:bg-destructive hover:text-destructive-foreground"
          disabled={selected.size === 0 || cancel.isPending}
          onClick={async () => {
            for (const id of selected) {
              await cancel.mutateAsync(id);
            }
            setSelected(new Set());
          }}
        >
          <X size={13} className="mr-1.5" /> Cancel Selected
        </Button>
      </div>

      <Card className="bg-card border-border">
        <CardContent className="p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                {["Time", "Channel", "Signal", "Waiting reason", "Expires in"].map(h => (
                  <th key={h} className="px-4 py-2.5 text-left font-semibold">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(pending as PendingRow[]).map(row => (
                <tr
                  key={row.id}
                  className={`border-b border-border cursor-pointer transition-colors ${
                    selected.has(row.id) ? "bg-primary/10" : "hover:bg-muted/20"
                  }`}
                  onClick={() =>
                    setSelected(prev => {
                      const next = new Set(prev);
                      if (next.has(row.id)) next.delete(row.id);
                      else next.add(row.id);
                      return next;
                    })
                  }
                >
                  <td className="px-4 py-2.5 text-muted-foreground text-xs whitespace-nowrap font-mono">
                    {row.created_at?.slice(5, 19) ?? "—"}
                  </td>
                  <td className="px-4 py-2.5 font-medium text-foreground">
                    {row.telegram_channel ?? "—"}
                  </td>
                  <td className="px-4 py-2.5 text-muted-foreground max-w-xs truncate">
                    {row.parsed_signal ?? "—"}
                  </td>
                  <td className="px-4 py-2.5 text-muted-foreground max-w-xs truncate">
                    {row.validation_result ?? "—"}
                  </td>
                  <td className="px-4 py-2.5">
                    {row.created_at ? (
                      <ExpiryCountdown
                        createdAt={row.created_at}
                        expiryMinutes={expiryMinutes}
                        now={now}
                      />
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
              {(pending as PendingRow[]).length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-10 text-center text-muted-foreground">
                    No pending signals
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}

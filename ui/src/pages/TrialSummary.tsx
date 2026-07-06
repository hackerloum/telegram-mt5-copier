import { useStats, useSyncHistory } from "@/api/queries";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { RefreshCw } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";

type StatPeriod = {
  pnl: number; wins: number; losses: number; win_rate: number;
  executed: number; waiting: number; failed: number; cancelled: number;
};

type ChannelRow = {
  channel: string; signals: number; pnl: number;
  executed: number; waiting: number; failed: number;
  wins: number; losses: number; avg_win: number; avg_loss: number;
};

function PeriodCard({ title, data }: { title: string; data: StatPeriod | undefined }) {
  if (!data) return null;
  const rows: [string, string | number][] = [
    ["Executed",  data.executed],
    ["Waiting",   data.waiting],
    ["Failed",    data.failed],
    ["Cancelled", data.cancelled],
    ["Wins",      data.wins],
    ["Losses",    data.losses],
    ["Win rate",  `${data.win_rate.toFixed(1)}%`],
  ];
  return (
    <Card className="bg-card border-border">
      <CardHeader className="pb-2"><CardTitle className="text-sm">{title}</CardTitle></CardHeader>
      <CardContent className="space-y-0 text-sm">
        {rows.map(([label, val]) => (
          <div key={label as string} className="flex justify-between items-center py-1.5 border-b border-border last:border-0">
            <span className="text-muted-foreground">{label}</span>
            <span className="font-medium text-foreground">{val}</span>
          </div>
        ))}
        <div className="flex justify-between items-center pt-3">
          <span className="text-sm font-medium text-foreground">P/L</span>
          <span className={`text-xl font-bold ${data.pnl > 0 ? "text-green-400" : data.pnl < 0 ? "text-red-400" : "text-muted-foreground"}`}>
            {data.pnl >= 0 ? "+" : ""}{data.pnl.toFixed(2)}
          </span>
        </div>
      </CardContent>
    </Card>
  );
}

export default function TrialSummary() {
  const { data: stats } = useStats();
  const sync = useSyncHistory();
  const qc = useQueryClient();

  const channels = (stats?.channel_performance ?? []) as ChannelRow[];

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-foreground">Trial Summary</h1>
        <Button
          size="sm"
          variant="outline"
          onClick={() => sync.mutate(undefined, { onSuccess: () => qc.invalidateQueries({ queryKey: ["stats"] }) })}
          disabled={sync.isPending}
        >
          <RefreshCw size={13} className="mr-1.5" />
          {sync.isPending ? "Syncing…" : "Sync MT5 History"}
        </Button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <PeriodCard title="Today"   data={stats?.today} />
        <PeriodCard title="7 Days"  data={stats?.week} />
        <PeriodCard title="30 Days" data={stats?.month} />
      </div>

      {channels.length > 0 && (
        <Card className="bg-card border-border">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Channel Performance (30d)</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                  {["Channel", "Signals", "Executed", "Win rate", "Avg win", "Avg loss", "Failed", "P/L"].map(h => (
                    <th key={h} className="px-4 py-2.5 text-left font-semibold">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {channels.map(ch => {
                  const pnl = parseFloat(String(ch.pnl ?? 0));
                  const wins = Number(ch.wins ?? 0);
                  const losses = Number(ch.losses ?? 0);
                  const closed = wins + losses;
                  const winRate = closed > 0 ? (wins / closed) * 100 : null;
                  return (
                    <tr key={ch.channel} className="border-b border-border hover:bg-muted/20">
                      <td className="px-4 py-2.5 font-medium text-foreground">{ch.channel}</td>
                      <td className="px-4 py-2.5 text-muted-foreground">{ch.signals}</td>
                      <td className="px-4 py-2.5 text-green-400">{ch.executed}</td>
                      <td className={`px-4 py-2.5 font-medium ${winRate === null ? "text-muted-foreground" : winRate >= 50 ? "text-green-400" : "text-red-400"}`}>
                        {winRate === null ? "—" : `${winRate.toFixed(0)}% (${wins}/${closed})`}
                      </td>
                      <td className="px-4 py-2.5 text-green-400">
                        {Number(ch.avg_win ?? 0) > 0 ? `+${Number(ch.avg_win).toFixed(2)}` : "—"}
                      </td>
                      <td className="px-4 py-2.5 text-red-400">
                        {Number(ch.avg_loss ?? 0) < 0 ? Number(ch.avg_loss).toFixed(2) : "—"}
                      </td>
                      <td className="px-4 py-2.5 text-red-400">{ch.failed}</td>
                      <td className={`px-4 py-2.5 font-bold ${pnl > 0 ? "text-green-400" : pnl < 0 ? "text-red-400" : "text-muted-foreground"}`}>
                        {pnl >= 0 ? "+" : ""}{pnl.toFixed(2)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

import { useStatus, useStats, useStartCopier, useStopCopier, useConnectMT5, useDailyPnl } from "@/api/queries";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { useQueryClient } from "@tanstack/react-query";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from "recharts";
import { Play, Square, RefreshCw, Plug } from "lucide-react";

function KpiCard({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <Card className="bg-card border-border">
      <CardContent className="pt-5 pb-4 px-5">
        <p className="text-[10px] font-semibold tracking-widest text-muted-foreground uppercase mb-2">{label}</p>
        <p className="text-3xl font-bold text-foreground leading-none">{value}</p>
        {sub && <p className="text-xs text-muted-foreground mt-1">{sub}</p>}
      </CardContent>
    </Card>
  );
}

export default function Dashboard() {
  const { data: status } = useStatus();
  const { data: stats } = useStats();
  const { data: dailyPnl = [] } = useDailyPnl(30);
  const startCopier = useStartCopier();
  const stopCopier = useStopCopier();
  const connectMT5 = useConnectMT5();
  const qc = useQueryClient();

  const account = status?.account;
  const today = stats?.today;
  const week = stats?.week;
  const month = stats?.month;

  function fmt(v: number | undefined) {
    if (v === undefined) return "—";
    return (v >= 0 ? "+" : "") + v.toFixed(2);
  }

  function fmtBalance(v: number | undefined) {
    if (v === undefined) return "—";
    return v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  return (
    <div className="space-y-6">
      {/* Toolbar */}
      <div className="flex items-center gap-2 flex-wrap">
        <Button variant="outline" size="sm" onClick={() => connectMT5.mutate()} disabled={connectMT5.isPending}>
          <Plug size={14} className="mr-1.5" /> Test MT5
        </Button>
        <Button variant="outline" size="sm" onClick={() => qc.invalidateQueries()}>
          <RefreshCw size={14} className="mr-1.5" /> Refresh
        </Button>
        <div className="flex-1" />
        <Button
          variant="outline"
          size="sm"
          onClick={() => stopCopier.mutate()}
          disabled={!status?.copier_running || stopCopier.isPending}
          className="border-destructive text-destructive hover:bg-destructive hover:text-destructive-foreground"
        >
          <Square size={14} className="mr-1.5" /> Stop
        </Button>
        <Button
          size="sm"
          onClick={() => startCopier.mutate()}
          disabled={!!status?.copier_running || startCopier.isPending}
        >
          <Play size={14} className="mr-1.5" /> Start Copier
        </Button>
      </div>

      {/* KPI row */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        <KpiCard label="Balance"        value={fmtBalance(account?.balance)} />
        <KpiCard label="Equity"         value={fmtBalance(account?.equity)} />
        <KpiCard label="Today P/L"      value={fmt(today?.pnl)}  sub={today ? `${today.executed} executed` : undefined} />
        <KpiCard label="7-Day P/L"      value={fmt(week?.pnl)}   sub={week  ? `${week.win_rate.toFixed(1)}% win rate` : undefined} />
        <KpiCard label="30-Day P/L"     value={fmt(month?.pnl)} />
        <KpiCard label="Win Rate (30D)" value={month ? `${month.win_rate.toFixed(1)}%` : "—"} sub={month ? `${month.wins}W / ${month.losses}L` : undefined} />
      </div>

      {Array.isArray(status?.channels) && status.channels.length > 0 && (
        <Card className="bg-card border-border">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold text-foreground">Channels</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-muted-foreground text-xs uppercase">
                  {["Channel", "Lot", "Listening", "Last signal"].map((heading) => (
                    <th key={heading} className="px-4 py-2 text-left font-semibold">{heading}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {status.channels.map((channel: {
                  identifier: string;
                  display_name?: string;
                  resolve_error?: string;
                  lot_override?: number | null;
                  enabled?: boolean;
                  resolve_status?: string;
                  last_status?: string;
                }) => (
                  <tr key={channel.identifier} className="border-b border-border">
                    <td className="px-4 py-2">
                      <div className="font-medium">{channel.display_name || channel.identifier}</div>
                      <div className="text-[11px] text-muted-foreground">{channel.identifier}</div>
                      {channel.resolve_error && (
                        <div className="text-[11px] text-destructive">{channel.resolve_error}</div>
                      )}
                    </td>
                    <td className="px-4 py-2">{channel.lot_override ?? "default"}</td>
                    <td className="px-4 py-2">
                      {!channel.enabled ? "Off" : channel.resolve_status === "error" ? "Not a member" : channel.resolve_status === "ok" ? "Yes" : "Waiting"}
                    </td>
                    <td className="px-4 py-2 text-muted-foreground">
                      {channel.last_status || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      {/* Chart + account detail */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="lg:col-span-2 bg-card border-border">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold text-foreground">
              Daily P/L — Last 30 Days
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={180}>
              <BarChart data={dailyPnl as { day: string; pnl: number }[]} barSize={10}>
                <XAxis
                  dataKey="day"
                  tick={{ fontSize: 10, fill: "#8B949E" }}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(v: string) => v.slice(5)}
                />
                <YAxis
                  tick={{ fontSize: 10, fill: "#8B949E" }}
                  axisLine={false}
                  tickLine={false}
                  width={46}
                />
                <Tooltip
                  contentStyle={{
                    background: "#161B22",
                    border: "1px solid #30363D",
                    borderRadius: 6,
                    fontSize: 12,
                  }}
                  labelStyle={{ color: "#CDD9E5" }}
                  formatter={(value: unknown) => {
                    const v = Number(value ?? 0);
                    return [(v >= 0 ? "+" : "") + v.toFixed(2), "P/L"];
                  }}
                />
                <Bar dataKey="pnl" radius={[3, 3, 0, 0]}>
                  {(dailyPnl as { day: string; pnl: number }[]).map((entry, index) => (
                    <Cell
                      key={`cell-${index}`}
                      fill={entry.pnl >= 0 ? "#2EA043" : "#F85149"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card className="bg-card border-border">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold text-foreground">Account</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {([
              ["Login",          account?.login ?? "—"],
              ["Open trades",    status?.open_positions ?? 0],
              ["Executed today", status?.todays_trades ?? 0],
              ["Signals today",  today?.executed ?? 0],
              ["Failed today",   today?.failed ?? 0],
              ["Waiting",        today?.waiting ?? 0],
            ] as [string, string | number][]).map(([label, val]) => (
              <div key={label} className="flex justify-between items-center">
                <span className="text-muted-foreground">{label}</span>
                <span className="font-medium text-foreground">{val}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

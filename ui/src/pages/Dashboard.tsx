import { useStatus, useStats, useStartCopier, useStopCopier, useConnectMT5 } from "@/api/queries";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { useQueryClient } from "@tanstack/react-query";
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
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
  const startCopier = useStartCopier();
  const stopCopier = useStopCopier();
  const connectMT5 = useConnectMT5();
  const qc = useQueryClient();

  const account = status?.account;
  const today = stats?.today;
  const week = stats?.week;
  const month = stats?.month;

  const pnlChartData = [
    { name: "Today", pnl: today?.pnl ?? 0 },
    { name: "7d",    pnl: week?.pnl ?? 0 },
    { name: "30d",   pnl: month?.pnl ?? 0 },
  ];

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
        <KpiCard label="Balance"       value={fmtBalance(account?.balance)} />
        <KpiCard label="Equity"        value={fmtBalance(account?.equity)} />
        <KpiCard label="Today P/L"     value={fmt(today?.pnl)}  sub={today ? `${today.executed} executed` : undefined} />
        <KpiCard label="7-Day P/L"     value={fmt(week?.pnl)}   sub={week  ? `${week.win_rate.toFixed(1)}% win rate` : undefined} />
        <KpiCard label="30-Day P/L"    value={fmt(month?.pnl)} />
        <KpiCard label="Win Rate (30D)" value={month ? `${month.win_rate.toFixed(1)}%` : "—"} sub={month ? `${month.wins}W / ${month.losses}L` : undefined} />
      </div>

      {/* Chart + account detail */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="lg:col-span-2 bg-card border-border">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold text-foreground">P/L Overview</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={180}>
              <AreaChart data={pnlChartData}>
                <defs>
                  <linearGradient id="pnlGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%"  stopColor="#2F81F7" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#2F81F7" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#8B949E" }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 11, fill: "#8B949E" }} axisLine={false} tickLine={false} width={50} />
                <Tooltip
                  contentStyle={{ background: "#161B22", border: "1px solid #30363D", borderRadius: 6, fontSize: 12 }}
                  labelStyle={{ color: "#CDD9E5" }}
                />
                <Area type="monotone" dataKey="pnl" stroke="#2F81F7" strokeWidth={2} fill="url(#pnlGrad)" />
              </AreaChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card className="bg-card border-border">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold text-foreground">Account</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {([
              ["Login",           account?.login ?? "—"],
              ["Open trades",     status?.open_positions ?? 0],
              ["Executed today",  status?.todays_trades ?? 0],
              ["Signals today",   today?.executed ?? 0],
              ["Failed today",    today?.failed ?? 0],
              ["Waiting",         today?.waiting ?? 0],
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

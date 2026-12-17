import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, FlaskConical, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Input } from "@/components/ui/input";
import { Card } from "@/components/ui/card";

const fields = [
  ["lot_per_position", "Lots per position", 0.001, 100, 0.001],
  ["initial", "Initial positions", 1, 10, 1],
  ["maximum", "Maximum per scalp", 1, 10, 1],
  ["risk_pct", "Total stop risk (%)", 0.01, 5, 0.01],
  ["atr_multiple", "Stop distance (× ATR)", 0.5, 5, 0.1],
  ["wait_minutes", "Entry window (min)", 1, 30, 1],
  ["max_losses", "Daily consecutive losses", 1, 20, 1],
  ["spread_pct", "Max spread (% of stop distance)", 0.1, 30, 0.1],
] as const;
const toggles = [
  ["additions", "Adaptive entries", "Add one leg at a time inside the zone while every leg is profitable."],
  ["momentum", "Confirm M1 and M5 momentum", "Require aligned EMAs, RSI and the latest closed candle before adding."],
  ["trailing", "Trail after breakeven", "Use M15 volatility to tighten stops after TP1."],
  ["reports", "Telegram decisions", "Uses the order alerts configured in Risk Settings."],
] as const;
type Policy = Record<typeof fields[number][0], number> & Record<typeof toggles[number][0], boolean> & {
  enabled: boolean; split: number[]; close_instruction: "protect" | "freeze";
};
type Item = { signal_id: number; channel: string; direction: string; symbol: string;
  tickets: number[]; last_reason: string; finished: boolean };
type Data = { config: Policy; recent: Item[]; cap: number; lot: number };
type Result = { opened: number; remaining: number; realized: number; equity: number; drawdown: number; events: string[] };
const example = `0,3665,3665.2,Let's scalping SELL gold slowly
10,3664,3664.2,XAUUSD SELL ENTRY 3662-3672 SL 3670 TP 3658 TP 3655 TP 3653 TP 3650
15,3663,3663.2
20,3657,3657.2
25,3654,3654.2
30,3652,3652.2
35,3649,3649.2`;

export default function SmartScalping() {
  const query = useQuery<Data>({ queryKey: ["smart"], queryFn: async () =>
    (await api.get("/smart-scalping")).data, refetchInterval: 5000 });
  const [draft, setDraft] = useState<Policy>();
  const [split, setSplit] = useState<string>();
  const [quotes, setQuotes] = useState(example);
  const [result, setResult] = useState<Result>();
  const [checks, setChecks] = useState<Record<string, boolean>>();
  async function checkDemo() {
    setBusy(true);
    setChecks(undefined);
    try {
      setChecks((await api.get("/smart-scalping/demo-check")).data.checks);
    } catch {
      toast.error("Could not check the demo connection");
    } finally { setBusy(false); }
  }
  const [busy, setBusy] = useState(false);
  const data = query.data;
  if (!data) return <p>{query.isError ? "Could not load Smart Scalping settings." : "Loading…"}</p>;
  const cfg = draft ?? data.config;
  const change = (updates: Partial<Policy>) => {
    setDraft({...cfg, ...updates});
    setResult(undefined);
  };
  const splitText = split ?? cfg.split.join(",");
  const valid = cfg.initial <= cfg.maximum && /^\s*(?:[1-9]|10)(?:\s*,\s*(?:[1-9]|10)){0,9}\s*$/.test(splitText)
    && fields.every(([key,,min,max,step]) => cfg[key] >= min && cfg[key] <= max && (step !== 1 || Number.isInteger(cfg[key])));
  const config = {...cfg, split: splitText.split(",").map(Number)};
  async function run(save: boolean) {
    if (!valid || !data) return;
    setBusy(true);
    try {
      if (save) {
        await api.put("/smart-scalping", config);
        await query.refetch();
        setDraft(undefined); setSplit(undefined); setChecks(undefined);
        toast.success("Smart Scalping settings saved");
      } else {
        setResult(undefined);
        setResult((await api.post("/smart-scalping/replay", {config, quotes, lot: data.lot, cap: data.cap}, {timeout: 60000})).data);
      }
    } catch {
      toast.error(save ? "Settings could not be saved" : "Check quote rows and timestamps, then try again");
    } finally { setBusy(false); }
  }
  return <div className="max-w-5xl space-y-5 text-sm">
    <div className="flex items-center gap-3">
      <Activity className="text-primary" /><h1 className="text-lg font-semibold">Smart Scalping</h1>
      <span className="rounded-full px-3 py-1 bg-accent text-xs">{data.config.enabled ? "Enabled" : "Off"}</span>
      <Button className="ml-auto" disabled={busy || !valid || (!draft && split === undefined)} onClick={() => run(true)}>Save settings</Button>
    </div>
    <Card className="p-5 flex items-center gap-5">
      <div className="flex-1 space-y-1"><h2 className="font-semibold">Adaptive market entries</h2>
        <p className="text-slate-400 text-xs">Applies to directional scalping heads-ups across enabled channels on MT5 hedging accounts. When off, new heads-ups use the standard single position. Stop the copier to stop new signals.</p>
        <p className="text-xs text-slate-400">Smart settings replace channel Max TP and TP split for these entries. Global risk limits still apply. Test on a demo account first.</p>
      </div>
      <Switch aria-label="Enable Smart Scalping" checked={cfg.enabled} onCheckedChange={enabled => change({enabled})}/>
    </Card>
    <Card className="px-5 py-4 space-y-3">
      <div className="flex gap-4 items-center justify-between">
        <div><h2 className="font-semibold">MT5 demo check</h2>
          <p className="text-xs text-slate-400">Checks the connected account and saved settings. No order is sent.</p>
        </div>
        <Button disabled={busy} variant="secondary" onClick={checkDemo}>Check demo</Button>
      </div>
      {checks && <div className="grid grid-cols-2 gap-2 text-xs">
        {Object.entries(checks).map(([name, ok]) => <p key={name} className={ok ? "text-emerald-300" : "text-amber-300"}>
          {ok ? "Pass" : "Check"} · {name}</p>)}
      </div>}
    </Card>
    <div className="grid xl:grid-cols-2 gap-4">
      <Card className="p-5 space-y-4">
        <h2 className="font-semibold flex gap-2 items-center"><ShieldCheck size={17}/> Position limits</h2>
        <div className="grid grid-cols-2 gap-3">
          {fields.map(([key,label,min,max,step]) => <label key={key} className="text-xs space-y-1.5">
            <span>{label}</span><Input type="number" min={min} max={max} step={step} value={cfg[key] || ""}
              onChange={e => change({[key]: Number(e.target.value)})}/></label>)}
          <label className="text-xs space-y-1.5"><span>Split from TP2 onward</span>
            <Input value={splitText} onChange={e => {setSplit(e.target.value); setResult(undefined);}}/></label>
        </div>
        {!valid && <p className="text-rose-300 text-xs">Check field limits, split counts and initial ≤ maximum.</p>}
        <p className={data.cap >= 0 && data.cap < cfg.maximum ? "text-amber-300 text-xs" : "text-slate-400 text-xs"}>
          Global open-trade cap {data.cap < 0 ? "unlimited" : data.cap} · Global default lot {data.lot}. Smart Scalping defaults to 0.01 lot per position. Lower lot caps and total stop risk still apply. If the broker minimum exceeds the remaining budget, the order is skipped.</p>
        <p className="text-xs text-slate-400">TP1 moves stops to entry. Counts apply in price order after TP1. Extra legs use the last exit. With TP1 alone there is no automatic profit exit.</p>
      </Card>
      <Card className="p-5 space-y-4">
        <h2 className="font-semibold">Market and channel rules</h2>
        {toggles.map(([key,title,hint]) => <div key={key} className="flex gap-3 items-center">
          <div className="flex-1"><p>{title}</p><p className="text-xs text-slate-400 mt-1">{hint}</p></div>
          <Switch aria-label={title} checked={cfg[key]} onCheckedChange={v => change({[key]:v})}/>
        </div>)}
        <label className="block text-xs">On cancel or close instruction
          <select className="block w-full rounded-md bg-input p-2 mt-2" value={cfg.close_instruction}
            onChange={e => change({close_instruction:e.target.value as Policy["close_instruction"]})}>
            <option value="protect">Stop additions and protect at entry when possible</option>
            <option value="freeze">Stop additions and retain stops</option>
          </select>
        </label>
        <p className="text-xs text-slate-400">Neither action forces a close. TP1 protection always applies.</p>
      </Card>
    </div>
    <Card className="p-5 space-y-3">
      <h2 className="font-semibold">Recent decisions</h2>
      {!data.recent.length && <p className="text-xs text-slate-400">No smart setups recorded yet.</p>}
      {data.recent.map(p => <div key={p.signal_id} className="border-t pt-3 text-xs">
        <span className="font-medium">{p.channel} · {p.symbol} {p.direction} · {p.tickets.length} entered {p.finished && "· Finished"}</span>
        <p className="text-slate-400 mt-1">{p.last_reason}</p></div>)}
    </Card>
    <Card className="p-5 space-y-3">
      <h2 className="font-semibold flex items-center gap-2"><FlaskConical size={17}/> Offline XAUUSD replay</h2>
      <p className="text-xs text-slate-400">Uses the form above without saving or trading. Paste historical quotes as seconds,bid,ask,optional message with no header. The synthetic example has no candle history, so momentum confirmation blocks additions. Include at least 15 closed M5 bars to test momentum.</p>
      <textarea aria-label="Historical quotes" className="bg-input rounded-md p-3 font-mono text-xs w-full h-40" value={quotes} onChange={e => {setQuotes(e.target.value); setResult(undefined);}}/>
      <Button variant="secondary" disabled={!valid || busy} onClick={() => run(false)}>Run simulation</Button>
      <p className="text-xs text-slate-400">$10,000 paper balance · 100 oz per lot · Quoted fills without fees or slippage. Uses global lot and position cap only.</p>
      {result && <div className="space-y-2"><p>{result.opened} entered · {result.remaining} open · Realized ${result.realized} · Equity ${result.equity} · Max drawdown ${result.drawdown}</p>
        <pre className="text-xs overflow-auto max-h-60 bg-background rounded p-3">{result.events.join("\n") || "No matching signals"}</pre></div>}
    </Card>
  </div>;
}

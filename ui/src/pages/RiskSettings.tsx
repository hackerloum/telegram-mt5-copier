import { useState, useEffect } from "react";
import { useSettings, useSaveSettings } from "@/api/queries";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Save } from "lucide-react";

type Form = Record<string, unknown>;

export default function RiskSettings() {
  const { data: settings } = useSettings();
  const save = useSaveSettings();
  const [form, setForm] = useState<Form>({});

  useEffect(() => {
    if (settings) setForm(settings as Form);
  }, [settings]);

  function setField(key: string, value: unknown) {
    setForm(prev => ({ ...prev, [key]: value }));
  }

  function Section({ title, children }: { title: string; children: React.ReactNode }) {
    return (
      <Card className="bg-card border-border">
        <CardHeader className="pb-3">
          <CardTitle className="text-sm">{title}</CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-4">
          {children}
        </CardContent>
      </Card>
    );
  }

  function Field({ label, k, type = "text" }: { label: string; k: string; type?: string }) {
    return (
      <div className="space-y-1.5">
        <Label className="text-xs text-muted-foreground">{label}</Label>
        <Input
          type={type}
          className="h-8 text-sm"
          value={String(form[k] ?? "")}
          onChange={e => setField(k, e.target.value)}
        />
      </div>
    );
  }

  function Toggle({ label, k, desc }: { label: string; k: string; desc?: string }) {
    return (
      <div className="flex items-center justify-between py-1">
        <div>
          <p className="text-sm font-medium text-foreground">{label}</p>
          {desc && <p className="text-xs text-muted-foreground">{desc}</p>}
        </div>
        <Switch
          checked={Boolean(form[k])}
          onCheckedChange={v => setField(k, v)}
        />
      </div>
    );
  }

  return (
    <div className="space-y-5 max-w-3xl">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-foreground">Risk Settings</h1>
        <Button size="sm" onClick={() => save.mutate(form)} disabled={save.isPending}>
          <Save size={13} className="mr-1.5" />
          {save.isPending ? "Saving…" : "Save"}
        </Button>
      </div>

      <Section title="Position Sizing">
        <Field label="Default lot" k="default_lot" type="number" />
        <Field label="Max lot" k="max_lot" type="number" />
        <Field label="Risk % per signal (0 = fixed lot)" k="risk_percent" type="number" />
        <Field label="Max open trades" k="max_open_trades" type="number" />
        <Field label="Daily loss limit ($)" k="daily_loss_limit" type="number" />
        <Field label="Drawdown pause (% of balance, 0 = off)" k="drawdown_pause_percent" type="number" />
        <Field label="Withdrawal alert at ($)" k="withdrawal_alert_amount" type="number" />
        <Field label="Pending expiry (min)" k="pending_expiry_minutes" type="number" />
        <Field label="Max spread" k="max_spread" type="number" />
      </Section>

      <Section title="Execution Controls">
        <Toggle label="Kill switch"              k="kill_switch"                    desc="Reject all new signals immediately" />
        <Toggle label="Demo mode only"           k="demo_mode"                      desc="Reject if not a demo account" />
        <Toggle label="One signal per symbol"    k="execute_one_signal_per_symbol" />
        <Toggle label="Layered zone entries"     k="layer_entries"                  desc="Spread orders across the entry range: first at market, deeper layers as limit orders at better prices" />
        <Toggle label="Partial close mode"       k="partial_close_enabled" />
        <Toggle label="Trial statistics mode"    k="trial_mode" />
        <Toggle label="Connection watchdog"      k="watchdog_enabled" />
      </Section>

      <Section title="SL / TP Validation">
        <Field label="Min SL distance"  k="min_sl_distance"  type="number" />
        <Field label="Min TP distance"  k="min_tp_distance"  type="number" />
        <Field label="Slippage guard"   k="slippage_guard"   type="number" />
        <Field label="Max entry chase (0 = strict)"  k="entry_chase_max"  type="number" />
        <Field label="TP buffer (fill early)"        k="tp_buffer"        type="number" />
        <Field label="Price sanity (% from live, 0 = off)"  k="price_sanity_percent"  type="number" />
      </Section>

      <Section title="Breakeven & Trailing Stop">
        <Toggle label="Breakeven enabled"  k="breakeven_enabled" />
        <div className="flex items-center justify-between py-1">
          <div>
            <p className="text-sm font-medium text-foreground">Adaptive break-even</p>
            <p className="text-xs text-muted-foreground">
              Trigger based on market volatility (ATR) instead of a fixed distance
            </p>
          </div>
          <Switch
            checked={String(form["breakeven_mode"] ?? "fixed") === "adaptive"}
            onCheckedChange={v => setField("breakeven_mode", v ? "adaptive" : "fixed")}
          />
        </div>

        {String(form["breakeven_mode"] ?? "fixed") === "adaptive" ? (
          <>
            <Field label="ATR period (bars)"        k="breakeven_atr_period"      type="number" />
            <Field label="Trigger × ATR"            k="breakeven_atr_multiplier"  type="number" />
            <Field label="Lock buffer × ATR"        k="breakeven_lock_atr"        type="number" />
          </>
        ) : (
          <Field label="Breakeven trigger (points)" k="breakeven_trigger_points"  type="number" />
        )}

        <Toggle label="Trailing stop enabled"  k="trailing_enabled" />
        <Field  label="Trailing start (points)"      k="trailing_start_points"     type="number" />
        <Field  label="Trailing distance (points)"   k="trailing_distance_points"  type="number" />
      </Section>

      <Section title="Session & News Filter">
        <Toggle label="Session filter"  k="session_filter_enabled" />
        <Field  label="Session start"   k="session_start" />
        <Field  label="Session end"     k="session_end" />
        <Toggle label="News filter"     k="news_filter_enabled" />
        <Field  label="Pause before news (min)"  k="news_pause_minutes_before"  type="number" />
        <Field  label="Pause after news (min)"   k="news_pause_minutes_after"   type="number" />
      </Section>

      <Section title="Notifications">
        <Toggle label="Desktop notifications"  k="notifications_enabled" />
        <Toggle label="Telegram alerts"        k="telegram_alerts_enabled" />
        <Field  label="Telegram bot token"     k="telegram_bot_token" />
        <Field  label="Telegram chat ID"       k="telegram_alert_chat_id" />
        <Toggle label="Daily Telegram report"  k="daily_report_enabled"    desc="Evening summary: P/L, trades, best/worst channel, balance" />
        <Field  label="Report hour (0-23)"     k="daily_report_hour"       type="number" />
        <Toggle label="Downtime alerts"        k="downtime_alerts_enabled" desc="Ping your Telegram if the listener dies and can't self-heal" />
      </Section>
    </div>
  );
}

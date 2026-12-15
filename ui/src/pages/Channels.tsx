import { useState } from "react";
import {
  useChannels, useAddChannel, useRemoveChannel,
  useSetChannelEnabled, useSaveChannelProfiles,
} from "@/api/queries";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Trash2, Plus, Save } from "lucide-react";

type Channel = {
  id: number;
  identifier: string;
  enabled: number;
  lot_override: number | null;
  max_trades_per_signal: number;
  pending_expiry_minutes: number;
  tp_mode: string;
  lot_mode: string;
  execution_mode: string;
  reverse_signal: number;
  disable_sl: number;
  disable_tp: number;
  tp_distribution: string;
  ai_min_score: number | null;
  display_name?: string;
  resolve_status?: string;
  resolve_error?: string;
};

type Edits = Record<number, Partial<Channel>>;

export default function Channels() {
  const { data: channels = [] } = useChannels();
  const addChannel = useAddChannel();
  const removeChannel = useRemoveChannel();
  const setEnabled = useSetChannelEnabled();
  const saveProfiles = useSaveChannelProfiles();
  const [identifier, setIdentifier] = useState("");
  const [edits, setEdits] = useState<Edits>({});

  function patch(id: number, field: keyof Channel, value: unknown) {
    setEdits(prev => ({ ...prev, [id]: { ...prev[id], [field]: value } }));
  }

  function handleSave() {
    const profiles = (channels as Channel[]).map((ch) => ({
      id: ch.id,
      lot_override: edits[ch.id]?.lot_override ?? ch.lot_override,
      max_trades_per_signal: edits[ch.id]?.max_trades_per_signal ?? ch.max_trades_per_signal,
      pending_expiry_minutes: edits[ch.id]?.pending_expiry_minutes ?? ch.pending_expiry_minutes,
      tp_mode: edits[ch.id]?.tp_mode ?? ch.tp_mode,
      lot_mode: edits[ch.id]?.lot_mode ?? ch.lot_mode,
      execution_mode: edits[ch.id]?.execution_mode ?? ch.execution_mode,
      reverse_signal: !!(edits[ch.id]?.reverse_signal ?? ch.reverse_signal),
      disable_sl:     !!(edits[ch.id]?.disable_sl ?? ch.disable_sl),
      disable_tp:     !!(edits[ch.id]?.disable_tp ?? ch.disable_tp),
      tp_distribution: String(edits[ch.id]?.tp_distribution ?? ch.tp_distribution ?? ""),
      ai_min_score: edits[ch.id]?.ai_min_score !== undefined
        ? edits[ch.id]?.ai_min_score
        : ch.ai_min_score ?? null,
    }));
    saveProfiles.mutate(profiles, { onSuccess: () => setEdits({}) });
  }

  return (
    <div className="space-y-5">
      <Card className="bg-card border-border">
        <CardHeader className="pb-3">
          <CardTitle className="text-sm">Add Channel</CardTitle>
        </CardHeader>
        <CardContent className="flex gap-2">
          <Input
            className="max-w-xs"
            placeholder="Web link, -100 id, or @username"
            value={identifier}
            onChange={e => setIdentifier(e.target.value)}
            onKeyDown={e => {
              if (e.key === "Enter" && identifier) {
                addChannel.mutate(identifier, { onSuccess: () => setIdentifier("") });
              }
            }}
          />
          <Button
            size="sm"
            onClick={() => addChannel.mutate(identifier, { onSuccess: () => setIdentifier("") })}
            disabled={!identifier || addChannel.isPending}
          >
            <Plus size={14} className="mr-1.5" /> Add
          </Button>
        </CardContent>
      </Card>

      <Card className="bg-card border-border">
        <CardHeader className="flex flex-row items-center justify-between pb-3">
          <CardTitle className="text-sm">Channel Profiles</CardTitle>
          <Button size="sm" onClick={handleSave} disabled={saveProfiles.isPending}>
            <Save size={13} className="mr-1.5" /> Save Profiles
          </Button>
        </CardHeader>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                  {["On", "Channel", "Lot", "Max TP", "Expiry min", "TP mode", "Lot mode", "Execution", "Reverse", "No SL", "No TP", "TP split", "AI min", ""].map(h => (
                    <th key={h} className="px-4 py-2.5 text-left font-semibold whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(channels as Channel[]).map((ch) => (
                  <tr key={ch.id} className="border-b border-border hover:bg-muted/20 transition-colors">
                    <td className="px-4 py-2">
                      <Switch
                        checked={!!ch.enabled}
                        onCheckedChange={v => setEnabled.mutate({ id: ch.id, enabled: v })}
                      />
                    </td>
                    <td className="px-4 py-2 font-medium text-foreground">
                      <div>{ch.display_name || ch.identifier}</div>
                      {ch.display_name && (
                        <div className="text-[11px] text-muted-foreground">{ch.identifier}</div>
                      )}
                      {ch.resolve_status === "error" && ch.resolve_error && (
                        <div className="text-[11px] text-destructive">{ch.resolve_error}</div>
                      )}
                    </td>
                    <td className="px-4 py-2">
                      <Input
                        className="w-20 h-7 text-xs"
                        type="number"
                        step="0.01"
                        placeholder="default"
                        defaultValue={ch.lot_override ?? ""}
                        onChange={e => patch(ch.id, "lot_override", e.target.value ? parseFloat(e.target.value) : null)}
                      />
                    </td>
                    <td className="px-4 py-2">
                      <Input
                        className="w-16 h-7 text-xs"
                        type="number"
                        defaultValue={ch.max_trades_per_signal}
                        onChange={e => patch(ch.id, "max_trades_per_signal", parseInt(e.target.value))}
                      />
                    </td>
                    <td className="px-4 py-2">
                      <Input
                        className="w-20 h-7 text-xs"
                        type="number"
                        defaultValue={ch.pending_expiry_minutes}
                        onChange={e => patch(ch.id, "pending_expiry_minutes", parseInt(e.target.value))}
                      />
                    </td>
                    <td className="px-4 py-2">
                      <Select
                        defaultValue={ch.tp_mode}
                        onValueChange={v => patch(ch.id, "tp_mode", v)}
                      >
                        <SelectTrigger className="h-7 text-xs w-24">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="all">All TPs</SelectItem>
                          <SelectItem value="tp1">TP1 only</SelectItem>
                        </SelectContent>
                      </Select>
                    </td>
                    <td className="px-4 py-2">
                      <Select
                        defaultValue={ch.lot_mode}
                        onValueChange={v => patch(ch.id, "lot_mode", v)}
                      >
                        <SelectTrigger className="h-7 text-xs w-28">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="same_per_tp">Same per TP</SelectItem>
                          <SelectItem value="split_total">Split total</SelectItem>
                        </SelectContent>
                      </Select>
                    </td>
                    <td className="px-4 py-2">
                      <Select
                        defaultValue={ch.execution_mode}
                        onValueChange={v => patch(ch.id, "execution_mode", v)}
                      >
                        <SelectTrigger className="h-7 text-xs w-32">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="multi_order">Multi order</SelectItem>
                          <SelectItem value="partial_close">Partial close</SelectItem>
                        </SelectContent>
                      </Select>
                    </td>
                    <td className="px-3 py-2 text-center">
                      <Switch
                        checked={!!(edits[ch.id]?.reverse_signal ?? ch.reverse_signal)}
                        onCheckedChange={v => patch(ch.id, "reverse_signal", v ? 1 : 0)}
                      />
                    </td>
                    <td className="px-3 py-2 text-center">
                      <Switch
                        checked={!!(edits[ch.id]?.disable_sl ?? ch.disable_sl)}
                        onCheckedChange={v => patch(ch.id, "disable_sl", v ? 1 : 0)}
                      />
                    </td>
                    <td className="px-3 py-2 text-center">
                      <Switch
                        checked={!!(edits[ch.id]?.disable_tp ?? ch.disable_tp)}
                        onCheckedChange={v => patch(ch.id, "disable_tp", v ? 1 : 0)}
                      />
                    </td>
                    <td className="px-3 py-2">
                      <Input
                        className="h-7 w-20 text-xs"
                        placeholder="3,2"
                        value={String(edits[ch.id]?.tp_distribution ?? ch.tp_distribution ?? "")}
                        onChange={e => patch(ch.id, "tp_distribution", e.target.value)}
                      />
                    </td>
                    <td className="px-3 py-2">
                      <Input
                        className="h-7 w-16 text-xs"
                        type="number"
                        min={1}
                        max={10}
                        placeholder="global"
                        defaultValue={ch.ai_min_score ?? ""}
                        onChange={e => patch(ch.id, "ai_min_score", e.target.value ? parseInt(e.target.value) : null)}
                      />
                    </td>
                    <td className="px-4 py-2">
                      <Button
                        variant="ghost"
                        size="sm"
                        className="text-destructive hover:text-destructive h-7 w-7 p-0"
                        onClick={() => removeChannel.mutate(ch.id)}
                      >
                        <Trash2 size={13} />
                      </Button>
                    </td>
                  </tr>
                ))}
                {(channels as Channel[]).length === 0 && (
                  <tr>
                    <td colSpan={14} className="px-4 py-10 text-center text-muted-foreground text-sm">
                      No channels added yet
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

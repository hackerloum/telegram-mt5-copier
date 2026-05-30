import { useState, useMemo } from "react";
import { useSignals } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Search } from "lucide-react";

type SignalRow = {
  id: number;
  created_at: string;
  telegram_channel: string | null;
  status: string;
  parsed_signal: string | null;
  validation_result: string | null;
  error_reason: string | null;
};

const STATUS_VARIANT: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  success: "default",
  partial_success: "default",
  pending_entry: "secondary",
  failed: "destructive",
  cancelled: "outline",
  info: "secondary",
};

const ALL_STATUSES = ["all", "success", "partial_success", "pending_entry", "failed", "cancelled"];

export default function SignalLog() {
  const { data: signals = [] } = useSignals();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");

  const filtered = useMemo(() => {
    const q = search.toLowerCase().trim();
    return (signals as SignalRow[]).filter(row => {
      if (statusFilter !== "all" && row.status !== statusFilter) return false;
      if (!q) return true;
      return (
        (row.telegram_channel ?? "").toLowerCase().includes(q) ||
        (row.parsed_signal ?? "").toLowerCase().includes(q) ||
        (row.validation_result ?? "").toLowerCase().includes(q) ||
        (row.error_reason ?? "").toLowerCase().includes(q)
      );
    });
  }, [signals, search, statusFilter]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <h1 className="text-lg font-semibold text-foreground">Signal Log</h1>
        <div className="flex items-center gap-2">
          <div className="relative">
            <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground pointer-events-none" />
            <Input
              className="pl-8 h-8 w-52 text-sm"
              placeholder="Search channel, signal…"
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
          </div>
          <Select value={statusFilter} onValueChange={setStatusFilter}>
            <SelectTrigger className="h-8 w-36 text-sm">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {ALL_STATUSES.map(s => (
                <SelectItem key={s} value={s}>
                  {s === "all" ? "All statuses" : s.replace(/_/g, " ")}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      <p className="text-xs text-muted-foreground">
        Showing {filtered.length} of {(signals as SignalRow[]).length} signals
      </p>

      <Card className="bg-card border-border">
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                  {["Time", "Channel", "Status", "Signal", "Validation", "Error"].map(h => (
                    <th key={h} className="px-4 py-2.5 text-left font-semibold whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {filtered.map(row => (
                  <tr key={row.id} className="border-b border-border hover:bg-muted/20 transition-colors">
                    <td className="px-4 py-2.5 text-muted-foreground whitespace-nowrap text-xs font-mono">
                      {row.created_at?.slice(5, 19) ?? "—"}
                    </td>
                    <td className="px-4 py-2.5 font-medium text-foreground">
                      {row.telegram_channel ?? "—"}
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge variant={STATUS_VARIANT[row.status] ?? "outline"} className="text-[10px]">
                        {row.status}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-muted-foreground max-w-xs truncate">
                      {row.parsed_signal ?? "—"}
                    </td>
                    <td className="px-4 py-2.5 text-muted-foreground max-w-xs truncate">
                      {row.validation_result ?? "—"}
                    </td>
                    <td className="px-4 py-2.5 text-destructive max-w-xs truncate text-xs">
                      {row.error_reason ?? ""}
                    </td>
                  </tr>
                ))}
                {filtered.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-4 py-10 text-center text-muted-foreground">
                      {search || statusFilter !== "all" ? "No signals match your filter" : "No signals yet"}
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

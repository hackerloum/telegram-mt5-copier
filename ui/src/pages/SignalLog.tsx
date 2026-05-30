import { useSignals } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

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

export default function SignalLog() {
  const { data: signals = [] } = useSignals();

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold text-foreground">Signal Log</h1>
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
                {(signals as SignalRow[]).map(row => (
                  <tr key={row.id} className="border-b border-border hover:bg-muted/20 transition-colors">
                    <td className="px-4 py-2.5 text-muted-foreground whitespace-nowrap text-xs font-mono">
                      {row.created_at?.slice(5, 19) ?? "—"}
                    </td>
                    <td className="px-4 py-2.5 font-medium text-foreground">
                      {row.telegram_channel ?? "—"}
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge
                        variant={STATUS_VARIANT[row.status] ?? "outline"}
                        className="text-[10px]"
                      >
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
                {(signals as SignalRow[]).length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-4 py-10 text-center text-muted-foreground">
                      No signals yet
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

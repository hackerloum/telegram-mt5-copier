import { useState } from "react";
import { useReplay } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Play } from "lucide-react";

type ReplayRow = {
  message_id: number;
  decision: string;
  signal: string;
  detail: string;
};

export default function Replay() {
  const [channel, setChannel] = useState("");
  const [limit, setLimit] = useState(25);
  const replay = useReplay();

  return (
    <div className="space-y-5">
      <h1 className="text-lg font-semibold text-foreground">Signal Replay</h1>

      <Card className="bg-card border-border">
        <CardContent className="pt-5 flex flex-wrap gap-4 items-end">
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Channel</Label>
            <Input
              className="w-60 h-8"
              placeholder="@channel or t.me/channel"
              value={channel}
              onChange={e => setChannel(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Message limit</Label>
            <Input
              className="w-24 h-8"
              type="number"
              min={1}
              max={100}
              value={limit}
              onChange={e => setLimit(parseInt(e.target.value) || 25)}
            />
          </div>
          <Button
            size="sm"
            disabled={!channel.trim() || replay.isPending}
            onClick={() => replay.mutate({ channel: channel.trim(), limit })}
          >
            <Play size={13} className="mr-1.5" />
            {replay.isPending ? "Running…" : "Run Replay"}
          </Button>
        </CardContent>
      </Card>

      {replay.data && (
        <Card className="bg-card border-border">
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                    {["Msg ID", "Decision", "Signal", "Detail"].map(h => (
                      <th key={h} className="px-4 py-2.5 text-left font-semibold">{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(replay.data as ReplayRow[]).map(row => (
                    <tr key={row.message_id} className="border-b border-border hover:bg-muted/20">
                      <td className="px-4 py-2.5 font-mono text-xs text-muted-foreground">{row.message_id}</td>
                      <td className="px-4 py-2.5">
                        <Badge
                          variant={row.decision.toLowerCase().includes("execute") ? "default" : "destructive"}
                          className="text-[10px]"
                        >
                          {row.decision}
                        </Badge>
                      </td>
                      <td className="px-4 py-2.5 text-muted-foreground max-w-xs truncate">{row.signal || "—"}</td>
                      <td className="px-4 py-2.5 text-muted-foreground max-w-sm truncate text-xs">{row.detail}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

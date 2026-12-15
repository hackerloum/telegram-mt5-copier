import { useState } from "react";
import { usePositions, useClosePosition, useCloseAll, useBreakeven } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { X, ChevronsDown } from "lucide-react";

type Position = {
  ticket: number;
  symbol: string;
  type: number;
  volume: number;
  price_open: number;
  price_current: number;
  sl: number;
  tp: number;
  profit: number;
  magic?: number;
};

// Same magic the copier stamps on its orders. Close / breakeven stay on these.
const COPIER_MAGIC = 20260529;

export default function Positions() {
  const { data: positions = [] } = usePositions();
  const closeOne = useClosePosition();
  const closeAll = useCloseAll();
  const breakeven = useBreakeven();
  const [selected, setSelected] = useState<number | null>(null);

  const positionList = positions as Position[];
  const copierCount = positionList.filter(pos => Number(pos.magic) === COPIER_MAGIC).length;
  const selectedPosition = positionList.find(pos => pos.ticket === selected) ?? null;
  const selectedIsCopier = selectedPosition !== null && Number(selectedPosition.magic) === COPIER_MAGIC;

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 flex-wrap">
        <h1 className="text-lg font-semibold text-foreground flex-1">Open Positions</h1>
        <Button
          variant="outline"
          size="sm"
          disabled={!selectedIsCopier || breakeven.isPending}
          onClick={() => { if (selected !== null) breakeven.mutate(selected); }}
        >
          <ChevronsDown size={13} className="mr-1.5" /> Breakeven
        </Button>
        <Button
          variant="outline"
          size="sm"
          className="border-destructive text-destructive hover:bg-destructive hover:text-destructive-foreground"
          disabled={!selectedIsCopier || closeOne.isPending}
          onClick={() => { if (selected !== null) closeOne.mutate(selected); }}
        >
          <X size={13} className="mr-1.5" /> Close Selected
        </Button>
        <Button
          variant="destructive"
          size="sm"
          disabled={copierCount === 0 || closeAll.isPending}
          onClick={() => closeAll.mutate()}
        >
          Close copier ({copierCount})
        </Button>
      </div>

      <Card className="bg-card border-border">
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                  {["Ticket", "Symbol", "Type", "Lot", "Open", "Current", "SL", "TP", "P/L"].map(h => (
                    <th key={h} className="px-4 py-2.5 text-left font-semibold whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {positionList.map(pos => {
                  const profit = parseFloat(String(pos.profit ?? 0));
                  const isLong = parseInt(String(pos.type)) === 0;
                  return (
                    <tr
                      key={pos.ticket}
                      className={`border-b border-border cursor-pointer transition-colors ${
                        selected === pos.ticket ? "bg-primary/10" : "hover:bg-muted/20"
                      }`}
                      onClick={() => setSelected(pos.ticket === selected ? null : pos.ticket)}
                    >
                      <td className="px-4 py-2.5 font-mono text-xs text-muted-foreground">{pos.ticket}</td>
                      <td className="px-4 py-2.5 font-semibold text-foreground">{pos.symbol}</td>
                      <td className="px-4 py-2.5">
                        <Badge variant={isLong ? "default" : "destructive"} className="text-[10px]">
                          {isLong ? "BUY" : "SELL"}
                        </Badge>
                      </td>
                      <td className="px-4 py-2.5 text-muted-foreground">{parseFloat(String(pos.volume)).toFixed(2)}</td>
                      <td className="px-4 py-2.5 text-muted-foreground font-mono text-xs">{parseFloat(String(pos.price_open)).toFixed(5)}</td>
                      <td className="px-4 py-2.5 text-foreground font-medium font-mono text-xs">{parseFloat(String(pos.price_current)).toFixed(5)}</td>
                      <td className="px-4 py-2.5 text-red-400 font-mono text-xs">{parseFloat(String(pos.sl)).toFixed(5)}</td>
                      <td className="px-4 py-2.5 text-green-400 font-mono text-xs">{parseFloat(String(pos.tp)).toFixed(5)}</td>
                      <td className={`px-4 py-2.5 font-bold text-xs ${
                        profit > 0 ? "text-green-400" : profit < 0 ? "text-red-400" : "text-muted-foreground"
                      }`}>
                        {profit >= 0 ? "+" : ""}{profit.toFixed(2)}
                      </td>
                    </tr>
                  );
                })}
                {positionList.length === 0 && (
                  <tr>
                    <td colSpan={9} className="px-4 py-10 text-center text-muted-foreground">
                      No open positions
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

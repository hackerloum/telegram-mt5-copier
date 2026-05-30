import { useState } from "react";
import { useSymbols, useAddSymbol, useDeleteSymbol } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Plus, Trash2 } from "lucide-react";

type SymbolRow = { telegram_symbol: string; mt5_symbol: string };

export default function Symbols() {
  const { data: symbols = [] } = useSymbols();
  const add = useAddSymbol();
  const del = useDeleteSymbol();
  const [tg, setTg] = useState("");
  const [mt, setMt] = useState("");

  function handleAdd() {
    if (!tg.trim() || !mt.trim()) return;
    add.mutate(
      { telegram_symbol: tg.trim().toUpperCase(), mt5_symbol: mt.trim() },
      { onSuccess: () => { setTg(""); setMt(""); } }
    );
  }

  return (
    <div className="space-y-5">
      <h1 className="text-lg font-semibold text-foreground">Symbol Mappings</h1>

      <Card className="bg-card border-border">
        <CardContent className="pt-5 flex flex-wrap gap-3 items-end">
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Telegram symbol</Label>
            <Input
              className="w-36 h-8"
              placeholder="GOLD"
              value={tg}
              onChange={e => setTg(e.target.value)}
              onKeyDown={e => e.key === "Enter" && handleAdd()}
            />
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">MT5 symbol</Label>
            <Input
              className="w-36 h-8"
              placeholder="XAUUSD"
              value={mt}
              onChange={e => setMt(e.target.value)}
              onKeyDown={e => e.key === "Enter" && handleAdd()}
            />
          </div>
          <Button size="sm" onClick={handleAdd} disabled={!tg.trim() || !mt.trim() || add.isPending}>
            <Plus size={13} className="mr-1.5" /> Add
          </Button>
        </CardContent>
      </Card>

      <Card className="bg-card border-border">
        <CardContent className="p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                <th className="px-4 py-2.5 text-left font-semibold">Telegram</th>
                <th className="px-4 py-2.5 text-left font-semibold">MT5</th>
                <th className="px-4 py-2.5 w-12" />
              </tr>
            </thead>
            <tbody>
              {(symbols as SymbolRow[]).map(row => (
                <tr key={row.telegram_symbol} className="border-b border-border hover:bg-muted/20">
                  <td className="px-4 py-2.5 font-medium text-foreground font-mono">{row.telegram_symbol}</td>
                  <td className="px-4 py-2.5 text-muted-foreground font-mono">{row.mt5_symbol}</td>
                  <td className="px-4 py-2.5 text-right">
                    <Button
                      variant="ghost"
                      size="sm"
                      className="text-destructive hover:text-destructive h-7 w-7 p-0"
                      onClick={() => del.mutate(row.telegram_symbol)}
                    >
                      <Trash2 size={13} />
                    </Button>
                  </td>
                </tr>
              ))}
              {(symbols as SymbolRow[]).length === 0 && (
                <tr>
                  <td colSpan={3} className="px-4 py-8 text-center text-muted-foreground">
                    No symbol mappings yet
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}

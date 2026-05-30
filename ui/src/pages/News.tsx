import { useState } from "react";
import { useNews, useAddNews, useDeleteNews } from "@/api/queries";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Plus, Trash2 } from "lucide-react";

type NewsRow = { id: number; title: string; starts_at: string; ends_at: string };

export default function News() {
  const { data: windows = [] } = useNews();
  const add = useAddNews();
  const del = useDeleteNews();
  const [title, setTitle] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");

  function handleAdd() {
    if (!title.trim() || !start.trim() || !end.trim()) return;
    add.mutate(
      { title: title.trim(), starts_at: start.trim(), ends_at: end.trim() },
      { onSuccess: () => { setTitle(""); setStart(""); setEnd(""); } }
    );
  }

  return (
    <div className="space-y-5">
      <h1 className="text-lg font-semibold text-foreground">News Windows</h1>

      <Card className="bg-card border-border">
        <CardContent className="pt-5 flex flex-wrap gap-3 items-end">
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Event title</Label>
            <Input className="w-44 h-8" placeholder="NFP" value={title} onChange={e => setTitle(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Starts at</Label>
            <Input className="w-44 h-8" placeholder="2025-01-01 13:30" value={start} onChange={e => setStart(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Ends at</Label>
            <Input className="w-44 h-8" placeholder="2025-01-01 14:00" value={end} onChange={e => setEnd(e.target.value)} />
          </div>
          <Button size="sm" onClick={handleAdd} disabled={!title.trim() || !start.trim() || !end.trim() || add.isPending}>
            <Plus size={13} className="mr-1.5" /> Add
          </Button>
        </CardContent>
      </Card>

      <Card className="bg-card border-border">
        <CardContent className="p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/40 text-muted-foreground text-xs uppercase tracking-wide">
                <th className="px-4 py-2.5 text-left font-semibold">Event</th>
                <th className="px-4 py-2.5 text-left font-semibold">Starts</th>
                <th className="px-4 py-2.5 text-left font-semibold">Ends</th>
                <th className="px-4 py-2.5 w-12" />
              </tr>
            </thead>
            <tbody>
              {(windows as NewsRow[]).map(row => (
                <tr key={row.id} className="border-b border-border hover:bg-muted/20">
                  <td className="px-4 py-2.5 font-medium text-foreground">{row.title}</td>
                  <td className="px-4 py-2.5 text-muted-foreground font-mono text-xs">{row.starts_at}</td>
                  <td className="px-4 py-2.5 text-muted-foreground font-mono text-xs">{row.ends_at}</td>
                  <td className="px-4 py-2.5 text-right">
                    <Button
                      variant="ghost"
                      size="sm"
                      className="text-destructive hover:text-destructive h-7 w-7 p-0"
                      onClick={() => del.mutate(row.id)}
                    >
                      <Trash2 size={13} />
                    </Button>
                  </td>
                </tr>
              ))}
              {(windows as NewsRow[]).length === 0 && (
                <tr>
                  <td colSpan={4} className="px-4 py-8 text-center text-muted-foreground">
                    No news windows defined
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

import { useState, useEffect } from "react";
import { useSettings, useSaveSettings } from "@/api/queries";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Sparkles, Eye, EyeOff, ExternalLink } from "lucide-react";
import { toast } from "sonner";

export default function AISettings() {
  const { data: settings } = useSettings();
  const save = useSaveSettings();

  const [enabled, setEnabled] = useState(false);
  const [apiKey, setApiKey] = useState("");
  const [minScore, setMinScore] = useState(6);
  const [showKey, setShowKey] = useState(false);

  // Sync from server
  useEffect(() => {
    if (!settings) return;
    const s = settings as Record<string, unknown>;
    setEnabled(Boolean(s.ai_enabled));
    setApiKey((s.claude_api_key as string) ?? "");
    setMinScore(Number(s.ai_min_score) || 6);
  }, [settings]);

  function handleSave() {
    save.mutate(
      { ai_enabled: enabled, claude_api_key: apiKey, ai_min_score: minScore },
      {
        onSuccess: () => toast.success("AI settings saved"),
        onError: () => toast.error("Failed to save"),
      }
    );
  }

  const scoreColor =
    minScore >= 8 ? "text-green-400" : minScore >= 5 ? "text-yellow-400" : "text-red-400";

  return (
    <div className="space-y-5 max-w-2xl">
      <div className="flex items-center gap-2">
        <Sparkles className="h-5 w-5 text-primary" />
        <h1 className="text-lg font-semibold">AI Signal Analysis</h1>
      </div>

      {/* Enable / disable */}
      <Card className="bg-card border-border">
        <CardHeader className="pb-3">
          <div className="flex items-center justify-between">
            <div>
              <CardTitle className="text-sm">Enable AI Analysis</CardTitle>
              <CardDescription className="text-xs mt-0.5">
                Use Claude AI to parse signals and score quality before executing
              </CardDescription>
            </div>
            <Switch checked={enabled} onCheckedChange={setEnabled} />
          </div>
        </CardHeader>
      </Card>

      {/* API Key */}
      <Card className="bg-card border-border">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Claude API Key</CardTitle>
          <CardDescription className="text-xs">
            Get yours at{" "}
            <a
              href="https://console.anthropic.com"
              target="_blank"
              rel="noreferrer"
              className="text-primary inline-flex items-center gap-0.5 hover:underline"
            >
              console.anthropic.com <ExternalLink className="h-3 w-3" />
            </a>
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-2">
          <div className="relative">
            <Input
              type={showKey ? "text" : "password"}
              placeholder="sk-ant-api03-..."
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              className="pr-10 font-mono text-sm"
            />
            <button
              type="button"
              onClick={() => setShowKey((v) => !v)}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
            >
              {showKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>
        </CardContent>
      </Card>

      {/* Minimum quality score */}
      <Card className="bg-card border-border">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Minimum Quality Score</CardTitle>
          <CardDescription className="text-xs">
            Signals scoring below this threshold are rejected before execution
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex items-center gap-4">
            <input
              type="range"
              min={1}
              max={10}
              value={minScore}
              onChange={(e) => setMinScore(Number(e.target.value))}
              className="flex-1 accent-primary"
            />
            <span className={`text-2xl font-bold w-12 text-center ${scoreColor}`}>
              {minScore}/10
            </span>
          </div>
          <div className="grid grid-cols-3 text-xs text-muted-foreground text-center">
            <span className="text-red-400">1-4 Poor</span>
            <span className="text-yellow-400">5-7 Acceptable</span>
            <span className="text-green-400">8-10 High quality</span>
          </div>
        </CardContent>
      </Card>

      {/* How it works */}
      <Card className="bg-card border-border border-dashed">
        <CardContent className="pt-4 space-y-2 text-xs text-muted-foreground">
          <p className="font-medium text-foreground">How it works</p>
          <ul className="space-y-1 list-disc list-inside">
            <li>Every Telegram signal is sent to Claude for parsing and scoring</li>
            <li>Claude extracts direction, symbol, entry, SL and TP even from messy text</li>
            <li>Signals below your minimum score are rejected before reaching MT5</li>
            <li>If the API call fails, the app falls back to the built-in regex parser</li>
            <li>Scores are shown as coloured badges in the Signal Log</li>
          </ul>
        </CardContent>
      </Card>

      <Button onClick={handleSave} disabled={save.isPending} className="w-full sm:w-auto">
        {save.isPending ? "Saving..." : "Save AI Settings"}
      </Button>
    </div>
  );
}

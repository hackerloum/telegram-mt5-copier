import { useState } from "react";
import { useSaveSetup } from "@/api/queries";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";
import { CheckCircle, ArrowRight, AlertCircle } from "lucide-react";
import { toast } from "sonner";

type Step = "welcome" | "telegram" | "mt5" | "done";

export default function Setup({ onComplete }: { onComplete: () => void }) {
  const [step, setStep] = useState<Step>("welcome");
  const [apiId, setApiId] = useState("");
  const [apiHash, setApiHash] = useState("");
  const [mt5Path, setMt5Path] = useState("");
  const [sessionName, setSessionName] = useState("tg_mt5_copier");
  const saveSetup = useSaveSetup();

  function handleSave() {
    saveSetup.mutate(
      {
        telegram_api_id: apiId,
        telegram_api_hash: apiHash,
        mt5_path: mt5Path,
        session_name: sessionName,
      },
      {
        onSuccess: () => setStep("done"),
        onError: (e: any) => {
          const detail = e?.response?.data?.detail ?? e?.message ?? "Unknown error";
          toast.error(`Failed to save: ${detail}`);
        },
      }
    );
  }

  // MT5 path is optional — allow skipping straight to save
  function handleSkipMt5() {
    setMt5Path("");
    saveSetup.mutate(
      {
        telegram_api_id: apiId,
        telegram_api_hash: apiHash,
        mt5_path: "",
        session_name: sessionName,
      },
      {
        onSuccess: () => setStep("done"),
        onError: (e: any) => {
          const detail = e?.response?.data?.detail ?? e?.message ?? "Unknown error";
          toast.error(`Failed to save: ${detail}`);
        },
      }
    );
  }

  return (
    <div className="flex items-center justify-center h-screen bg-background">
      <Card className="w-full max-w-md border-border">
        {step === "welcome" && (
          <>
            <CardHeader>
              <CardTitle className="text-xl">Welcome to TG → MT5 Copier</CardTitle>
              <CardDescription>
                Let's set up your credentials. This only takes a minute.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <p className="text-sm text-muted-foreground">
                You'll need your <strong>Telegram API credentials</strong> from{" "}
                <span className="text-primary">my.telegram.org</span> and
                optionally your <strong>MetaTrader 5 terminal path</strong>.
              </p>
              <Button className="w-full" onClick={() => setStep("telegram")}>
                Get Started <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
            </CardContent>
          </>
        )}

        {step === "telegram" && (
          <>
            <CardHeader>
              <CardTitle className="text-base">Telegram API Credentials</CardTitle>
              <CardDescription>
                Get these from <strong>my.telegram.org</strong> → API
                Development Tools
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-1">
                <Label>API ID</Label>
                <Input
                  placeholder="12345678"
                  value={apiId}
                  onChange={(e) => setApiId(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label>API Hash</Label>
                <Input
                  placeholder="0123456789abcdef0123456789abcdef"
                  value={apiHash}
                  onChange={(e) => setApiHash(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label>
                  Session Name{" "}
                  <span className="text-muted-foreground text-xs">(optional)</span>
                </Label>
                <Input
                  value={sessionName}
                  onChange={(e) => setSessionName(e.target.value)}
                />
              </div>
              <Button
                className="w-full"
                disabled={!apiId || !apiHash}
                onClick={() => setStep("mt5")}
              >
                Next <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
            </CardContent>
          </>
        )}

        {step === "mt5" && (
          <>
            <CardHeader>
              <CardTitle className="text-base">MetaTrader 5 Path</CardTitle>
              <CardDescription>
                Optional — leave blank to use the default MT5 installation.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-1">
                <Label>
                  MT5 Terminal Path{" "}
                  <span className="text-muted-foreground text-xs">(optional)</span>
                </Label>
                <Input
                  placeholder="C:\Program Files\MetaTrader 5\terminal64.exe"
                  value={mt5Path}
                  onChange={(e) => setMt5Path(e.target.value)}
                />
              </div>

              {saveSetup.isError && (
                <div className="flex items-center gap-2 text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded px-3 py-2">
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                  <span>
                    {(saveSetup.error as any)?.response?.data?.detail ??
                      (saveSetup.error as any)?.message ??
                      "Save failed — check server is running"}
                  </span>
                </div>
              )}

              <Button
                className="w-full"
                onClick={handleSave}
                disabled={saveSetup.isPending}
              >
                {saveSetup.isPending ? "Saving…" : "Save & Continue"}
                <ArrowRight className="ml-2 h-4 w-4" />
              </Button>

              <Button
                variant="ghost"
                className="w-full text-muted-foreground text-xs"
                onClick={handleSkipMt5}
                disabled={saveSetup.isPending}
              >
                Skip — use default MT5 path
              </Button>
            </CardContent>
          </>
        )}

        {step === "done" && (
          <>
            <CardHeader>
              <CardTitle className="text-base flex items-center gap-2">
                <CheckCircle className="text-green-500 h-5 w-5" />
                You're all set!
              </CardTitle>
              <CardDescription>
                Your credentials have been saved. You can update them anytime in
                Settings.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Button className="w-full" onClick={onComplete}>
                Open Dashboard <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
            </CardContent>
          </>
        )}
      </Card>
    </div>
  );
}

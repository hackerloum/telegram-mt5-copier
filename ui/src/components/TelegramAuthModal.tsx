import { useState, useEffect } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  useSendCode,
  useSignIn,
  useSignIn2FA,
  useSettings,
  useSaveSettings,
} from "@/api/queries";
import { toast } from "sonner";

type Step = "phone" | "code" | "password" | "done";

export function TelegramAuthModal({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const [step, setStep] = useState<Step>("phone");
  const [phone, setPhone] = useState("");
  const [codeHash, setCodeHash] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");

  const sendCode = useSendCode();
  const signIn = useSignIn();
  const signIn2FA = useSignIn2FA();

  // ── Proxy config ──────────────────────────────────────────────────────
  const { data: settings } = useSettings();
  const saveSettings = useSaveSettings();
  const [showProxy, setShowProxy] = useState(false);
  const [proxyEnabled, setProxyEnabled] = useState(false);
  const [proxyType, setProxyType] = useState("socks5");
  const [proxyHost, setProxyHost] = useState("");
  const [proxyPort, setProxyPort] = useState("");
  const [proxySecret, setProxySecret] = useState("");
  const [proxyUser, setProxyUser] = useState("");
  const [proxyPass, setProxyPass] = useState("");

  useEffect(() => {
    if (!settings) return;
    setProxyEnabled(Boolean(settings.telegram_proxy_enabled));
    setProxyType((settings.telegram_proxy_type as string) || "socks5");
    setProxyHost((settings.telegram_proxy_host as string) || "");
    setProxyPort(String(settings.telegram_proxy_port ?? "") === "0" ? "" : String(settings.telegram_proxy_port ?? ""));
    setProxySecret((settings.telegram_proxy_secret as string) || "");
    setProxyUser((settings.telegram_proxy_user as string) || "");
    setProxyPass((settings.telegram_proxy_password as string) || "");
    if (settings.telegram_proxy_enabled) setShowProxy(true);
  }, [settings]);

  function handleSaveProxy() {
    saveSettings.mutate(
      {
        telegram_proxy_enabled: proxyEnabled,
        telegram_proxy_type: proxyType,
        telegram_proxy_host: proxyHost,
        telegram_proxy_port: Number(proxyPort) || 0,
        telegram_proxy_secret: proxySecret,
        telegram_proxy_user: proxyUser,
        telegram_proxy_password: proxyPass,
      },
      { onSuccess: () => toast.success("Proxy saved — now send the code") }
    );
  }

  function handleSendCode() {
    sendCode.mutate(phone, {
      onSuccess: (data) => {
        setCodeHash(data.phone_code_hash);
        setStep("code");
      },
      onError: (e: any) =>
        toast.error(e.response?.data?.detail ?? "Failed to send code"),
    });
  }

  function handleSignIn() {
    signIn.mutate(
      { phone, code, phone_code_hash: codeHash },
      {
        onSuccess: (data) => {
          if (data.needs_password) {
            setStep("password");
          } else {
            setStep("done");
            toast.success("Telegram connected!");
          }
        },
        onError: (e: any) =>
          toast.error(e.response?.data?.detail ?? "Sign-in failed"),
      }
    );
  }

  function handleSignIn2FA() {
    signIn2FA.mutate(password, {
      onSuccess: () => {
        setStep("done");
        toast.success("Telegram connected!");
      },
      onError: (e: any) =>
        toast.error(e.response?.data?.detail ?? "2FA failed"),
    });
  }

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="sm:max-w-sm">
        <DialogHeader>
          <DialogTitle>Connect Telegram Account</DialogTitle>
        </DialogHeader>

        {step === "phone" && (
          <div className="space-y-4 pt-2">
            <div className="space-y-1">
              <Label>Phone Number</Label>
              <Input
                placeholder="+447911123456"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
              />
            </div>
            <Button
              className="w-full"
              onClick={handleSendCode}
              disabled={!phone || sendCode.isPending}
            >
              {sendCode.isPending ? "Sending…" : "Send Code"}
            </Button>

            {/* ── Proxy section (for networks that block Telegram) ── */}
            <div className="border-t border-border pt-3">
              <button
                type="button"
                onClick={() => setShowProxy((v) => !v)}
                className="text-xs text-muted-foreground hover:text-foreground"
              >
                {showProxy ? "▾" : "▸"} Network / Proxy{" "}
                {proxyEnabled && <span className="text-yellow-400">(on)</span>}
              </button>

              {showProxy && (
                <div className="space-y-3 mt-3">
                  <p className="text-xs text-muted-foreground">
                    If Telegram is blocked on your network, route it through a
                    proxy. Get a free MTProto proxy from a t.me/proxy link or use
                    a SOCKS5 proxy.
                  </p>
                  <div className="flex items-center justify-between">
                    <Label className="text-xs">Use proxy</Label>
                    <Switch checked={proxyEnabled} onCheckedChange={setProxyEnabled} />
                  </div>

                  {proxyEnabled && (
                    <>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => setProxyType("socks5")}
                          className={`flex-1 text-xs py-1.5 rounded border ${proxyType === "socks5" ? "bg-primary/20 border-primary text-primary" : "border-border text-muted-foreground"}`}
                        >
                          SOCKS5
                        </button>
                        <button
                          type="button"
                          onClick={() => setProxyType("mtproto")}
                          className={`flex-1 text-xs py-1.5 rounded border ${proxyType === "mtproto" ? "bg-primary/20 border-primary text-primary" : "border-border text-muted-foreground"}`}
                        >
                          MTProto
                        </button>
                      </div>
                      <div className="grid grid-cols-3 gap-2">
                        <div className="col-span-2 space-y-1">
                          <Label className="text-xs">Host / IP</Label>
                          <Input
                            className="text-sm"
                            placeholder="1.2.3.4"
                            value={proxyHost}
                            onChange={(e) => setProxyHost(e.target.value)}
                          />
                        </div>
                        <div className="space-y-1">
                          <Label className="text-xs">Port</Label>
                          <Input
                            className="text-sm"
                            placeholder="443"
                            value={proxyPort}
                            onChange={(e) => setProxyPort(e.target.value)}
                          />
                        </div>
                      </div>
                      {proxyType === "mtproto" ? (
                        <div className="space-y-1">
                          <Label className="text-xs">Secret</Label>
                          <Input
                            className="text-sm font-mono"
                            placeholder="ee0123..."
                            value={proxySecret}
                            onChange={(e) => setProxySecret(e.target.value)}
                          />
                        </div>
                      ) : (
                        <div className="grid grid-cols-2 gap-2">
                          <div className="space-y-1">
                            <Label className="text-xs">User (optional)</Label>
                            <Input
                              className="text-sm"
                              value={proxyUser}
                              onChange={(e) => setProxyUser(e.target.value)}
                            />
                          </div>
                          <div className="space-y-1">
                            <Label className="text-xs">Password (optional)</Label>
                            <Input
                              className="text-sm"
                              type="password"
                              value={proxyPass}
                              onChange={(e) => setProxyPass(e.target.value)}
                            />
                          </div>
                        </div>
                      )}
                    </>
                  )}

                  <Button
                    variant="outline"
                    className="w-full text-xs"
                    onClick={handleSaveProxy}
                    disabled={saveSettings.isPending}
                  >
                    {saveSettings.isPending ? "Saving…" : "Save proxy settings"}
                  </Button>
                </div>
              )}
            </div>
          </div>
        )}

        {step === "code" && (
          <div className="space-y-4 pt-2">
            <p className="text-sm text-muted-foreground">
              Enter the code Telegram sent to <strong>{phone}</strong>
            </p>
            <div className="space-y-1">
              <Label>Verification Code</Label>
              <Input
                placeholder="12345"
                value={code}
                onChange={(e) => setCode(e.target.value)}
              />
            </div>
            <Button
              className="w-full"
              onClick={handleSignIn}
              disabled={!code || signIn.isPending}
            >
              {signIn.isPending ? "Signing in…" : "Sign In"}
            </Button>
          </div>
        )}

        {step === "password" && (
          <div className="space-y-4 pt-2">
            <p className="text-sm text-muted-foreground">
              Your account has two-step verification enabled.
            </p>
            <div className="space-y-1">
              <Label>Cloud Password</Label>
              <Input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            <Button
              className="w-full"
              onClick={handleSignIn2FA}
              disabled={!password || signIn2FA.isPending}
            >
              {signIn2FA.isPending ? "Verifying…" : "Submit"}
            </Button>
          </div>
        )}

        {step === "done" && (
          <div className="pt-2 text-center space-y-3">
            <p className="text-sm text-green-500 font-medium">
              ✓ Telegram connected
            </p>
            <Button className="w-full" onClick={onClose}>
              Close
            </Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

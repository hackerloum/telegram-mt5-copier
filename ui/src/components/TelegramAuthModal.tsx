import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useSendCode, useSignIn, useSignIn2FA } from "@/api/queries";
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

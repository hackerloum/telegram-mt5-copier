import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { useStatus, useAuthStatus } from "@/api/queries";
import { TelegramAuthModal } from "@/components/TelegramAuthModal";

export function Header() {
  const { data: status } = useStatus();
  const { data: authStatus } = useAuthStatus();
  const [showAuth, setShowAuth] = useState(false);

  return (
    <header className="h-12 border-b border-border bg-card flex items-center px-6 gap-4 shrink-0">
      <span className="text-xs text-muted-foreground font-medium">MT5</span>
      <Badge
        variant={status?.mt5_connected ? "default" : "destructive"}
        className="text-[10px] h-5"
      >
        {status?.mt5_connected ? "Connected" : "Disconnected"}
      </Badge>

      <span className="text-border select-none">|</span>

      <span className="text-xs text-muted-foreground font-medium">Telegram</span>
      <Badge
        variant={status?.telegram_running ? "default" : "destructive"}
        className="text-[10px] h-5"
      >
        {status?.telegram_running ? "Running" : "Stopped"}
      </Badge>

      <span className="text-border select-none">|</span>

      <span className="text-xs text-muted-foreground font-medium">Copier</span>
      <Badge
        variant={status?.copier_running ? "default" : "secondary"}
        className="text-[10px] h-5"
      >
        {status?.copier_running ? "Active" : "Idle"}
      </Badge>

      <div className="ml-auto flex items-center gap-3">
        {authStatus?.authorized ? (
          <span className="text-xs text-green-500 flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-green-500 inline-block" />
            Telegram
          </span>
        ) : (
          <button
            onClick={() => setShowAuth(true)}
            className="text-xs px-2 py-1 rounded bg-yellow-500/10 text-yellow-400 border border-yellow-500/30 hover:bg-yellow-500/20 transition-colors"
          >
            ⚠ Telegram not connected
          </button>
        )}
        <span className="text-xs text-muted-foreground">
          {status?.account?.login ? `Account ${status.account.login}` : "—"}
        </span>
      </div>
      <TelegramAuthModal open={showAuth} onClose={() => setShowAuth(false)} />
    </header>
  );
}

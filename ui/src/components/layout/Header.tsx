import { Badge } from "@/components/ui/badge";
import { useStatus } from "@/api/queries";

export function Header() {
  const { data: status } = useStatus();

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

      <div className="ml-auto text-xs text-muted-foreground">
        {status?.account?.login ? `Account ${status.account.login}` : "—"}
      </div>
    </header>
  );
}

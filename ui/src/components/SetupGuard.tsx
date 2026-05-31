import { useEffect, useState } from "react";
import { useSetupStatus } from "@/api/queries";
import Setup from "@/pages/Setup";
import { useQueryClient } from "@tanstack/react-query";

/** Shown while we can't reach the backend yet */
function WaitingForServer({ attempt }: { attempt: number }) {
  return (
    <div className="flex flex-col items-center justify-center h-screen gap-4 text-muted-foreground text-sm">
      <div className="flex items-center gap-2">
        <div className="w-4 h-4 border-2 border-primary border-t-transparent rounded-full animate-spin" />
        Starting server… {attempt > 2 ? `(attempt ${attempt})` : ""}
      </div>
      {attempt > 5 && (
        <p className="text-xs text-muted-foreground max-w-xs text-center">
          This is taking longer than expected. Make sure the app was installed
          correctly and MetaTrader 5 is not blocking it.
        </p>
      )}
    </div>
  );
}

export function SetupGuard({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();
  const [attempt, setAttempt] = useState(0);

  // Poll every 1.5 s until server responds
  const { data, isLoading, isError } = useSetupStatus();

  useEffect(() => {
    if (!isError) return;
    // Server not reachable — retry after 1.5 s
    const t = setTimeout(() => {
      setAttempt((a) => a + 1);
      qc.invalidateQueries({ queryKey: ["setup-status"] });
    }, 1500);
    return () => clearTimeout(t);
  }, [isError, attempt, qc]);

  // Still connecting
  if (isLoading || isError) {
    return <WaitingForServer attempt={attempt} />;
  }

  // Server responded but not configured → show wizard
  if (!data?.configured) {
    return (
      <Setup
        onComplete={() => qc.invalidateQueries({ queryKey: ["setup-status"] })}
      />
    );
  }

  // All good — show the app
  return <>{children}</>;
}

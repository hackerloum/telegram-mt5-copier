import { useSetupStatus } from "@/api/queries";
import Setup from "@/pages/Setup";
import { useQueryClient } from "@tanstack/react-query";

export function SetupGuard({ children }: { children: React.ReactNode }) {
  const { data, isLoading } = useSetupStatus();
  const qc = useQueryClient();

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-screen text-muted-foreground text-sm">
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 border-2 border-primary border-t-transparent rounded-full animate-spin" />
          Starting server…
        </div>
      </div>
    );
  }

  if (!data?.configured) {
    return (
      <Setup
        onComplete={() => qc.invalidateQueries({ queryKey: ["setup-status"] })}
      />
    );
  }

  return <>{children}</>;
}

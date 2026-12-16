import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api } from "./client";
import { notify } from "@/lib/notify";

const errMsg = (e: unknown) =>
  e instanceof Error ? e.message : "Request failed";

// ── Status ────────────────────────────────────────────────────────────
export const useStatus = () =>
  useQuery({ queryKey: ["status"], queryFn: () => api.get("/status").then(r => r.data), refetchInterval: 5000 });

// ── Stats ─────────────────────────────────────────────────────────────
export const useStats = () =>
  useQuery({ queryKey: ["stats"], queryFn: () => api.get("/stats").then(r => r.data), refetchInterval: 10000 });

export const useDailyPnl = (days = 30) =>
  useQuery({
    queryKey: ["daily-pnl", days],
    queryFn: () => api.get(`/stats/daily?days=${days}`).then(r => r.data),
    refetchInterval: 30000,
  });

// ── Copier control ────────────────────────────────────────────────────
export const useStartCopier = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post("/copier/start").then(r => r.data),
    onSuccess: (d: { ok: boolean; message?: string }) => {
      qc.invalidateQueries({ queryKey: ["status"] });
      if (d?.ok) {
        toast.success(d.message ?? "Copier started");
        notify("TG-MT5 Copier", "Copier started — monitoring channels");
      } else toast.error(d.message ?? "Copier failed to start");
    },
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};
export const useStopCopier = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post("/copier/stop").then(r => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["status"] });
      toast.info("Copier stopped");
      notify("TG-MT5 Copier", "Copier stopped");
    },
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};
export const useConnectMT5 = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post("/mt5/connect").then(r => r.data),
    onSuccess: (d: { ok: boolean; error?: string }) => {
      qc.invalidateQueries({ queryKey: ["status"] });
      if (d?.ok) toast.success("MT5 connected");
      else toast.error(d?.error ?? "MT5 connection failed");
    },
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};

// ── Channels ──────────────────────────────────────────────────────────
export const useChannels = () =>
  useQuery({ queryKey: ["channels"], queryFn: () => api.get("/channels").then(r => r.data) });
export const useAddChannel = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (identifier: string) => api.post("/channels", { identifier }).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["channels"] }),
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};
export const useRemoveChannel = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.delete(`/channels/${id}`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["channels"] }),
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};
export const useSetChannelEnabled = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) =>
      api.patch(`/channels/${id}/enabled`, null, { params: { enabled } }).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["channels"] }),
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};
export const useSaveChannelProfiles = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (profiles: unknown[]) => api.put("/channels/profiles", profiles).then(r => r.data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["channels"] }); toast.success("Channel profiles saved"); },
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};

// ── Signals ───────────────────────────────────────────────────────────
export const useSignals = () =>
  useQuery({ queryKey: ["signals"], queryFn: () => api.get("/signals").then(r => r.data), refetchInterval: 5000 });
export const usePending = () =>
  useQuery({ queryKey: ["pending"], queryFn: () => api.get("/signals/pending").then(r => r.data), refetchInterval: 3000 });
export const useCancelPending = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.delete(`/signals/pending/${id}`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["pending"] }),
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};

// ── Positions ─────────────────────────────────────────────────────────
export const usePositions = () =>
  useQuery({ queryKey: ["positions"], queryFn: () => api.get("/positions").then(r => r.data), refetchInterval: 5000 });
export const useClosePosition = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (ticket: number) => api.post(`/positions/${ticket}/close`).then(r => r.data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["positions"] }); toast.success("Position closed"); },
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};
export const useCloseAll = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post("/positions/close-all").then(r => r.data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["positions"] }); toast.success("All positions closed"); },
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};
export const useBreakeven = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (ticket: number) => api.post(`/positions/${ticket}/breakeven`).then(r => r.data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["positions"] }); toast.success("SL moved to breakeven"); },
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};

// ── Settings ──────────────────────────────────────────────────────────
export const useSettings = () =>
  useQuery({ queryKey: ["settings"], queryFn: () => api.get("/settings").then(r => r.data) });
export const useSaveSettings = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api.put("/settings", body).then(r => r.data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["settings"] }); toast.success("Settings saved"); },
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};

// ── Symbols ───────────────────────────────────────────────────────────
export const useSymbols = () =>
  useQuery({ queryKey: ["symbols"], queryFn: () => api.get("/symbols").then(r => r.data) });
export const useAddSymbol = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { telegram_symbol: string; mt5_symbol: string }) =>
      api.post("/symbols", body).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["symbols"] }),
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};
export const useDeleteSymbol = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sym: string) => api.delete(`/symbols/${sym}`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["symbols"] }),
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};

// ── News ──────────────────────────────────────────────────────────────
export const useNews = () =>
  useQuery({ queryKey: ["news"], queryFn: () => api.get("/news").then(r => r.data) });
export const useAddNews = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { title: string; starts_at: string; ends_at: string }) =>
      api.post("/news", body).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["news"] }),
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};
export const useDeleteNews = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.delete(`/news/${id}`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["news"] }),
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};

// ── Replay ────────────────────────────────────────────────────────────
export const useReplay = () =>
  useMutation({
    mutationFn: (body: { channel: string; limit: number }) =>
      api.post("/replay", body).then(r => r.data),
    onError: (e: unknown) => toast.error(errMsg(e)),
  });

// ── History / Tools ───────────────────────────────────────────────────
export const useSyncHistory = () =>
  useMutation({
    mutationFn: () => api.post("/history/sync").then(r => r.data),
    onSuccess: (d: { ok: boolean; synced?: number }) =>
      d?.ok ? toast.success(`Synced ${d.synced ?? 0} trades`) : toast.error("Sync failed"),
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
export const useExportCSV = () =>
  useMutation({
    mutationFn: () => api.post("/tools/export").then(r => r.data),
    onSuccess: (d: { signals_path?: string }) =>
      toast.success("Exported to " + (d?.signals_path ?? "exports folder")),
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
export const useVPSScript = () =>
  useMutation({
    mutationFn: () => api.post("/tools/vps-script").then(r => r.data),
    onSuccess: (d: { path?: string }) => toast.success("Script created: " + (d?.path ?? "")),
    onError: (e: unknown) => toast.error(errMsg(e)),
  });

// ── Setup ────────────────────────────────────────────────────────────────
export function useSetupStatus() {
  return useQuery({
    queryKey: ["setup-status"],
    retry: 0,        // SetupGuard retries on its own timer — don't double-retry
    staleTime: 0,    // always re-fetch when invalidated
    queryFn: () =>
      api.get("/setup/status").then(
        (r) =>
          r.data as {
            configured: boolean;
            has_api_id: boolean;
            has_api_hash: boolean;
            has_mt5_path: boolean;
            session_name: string;
          }
      ),
  });
}

export function useSaveSetup() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: {
      telegram_api_id: string;
      telegram_api_hash: string;
      mt5_path: string;
      session_name: string;
    }) => api.post("/setup/save", body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["setup-status"] }),
  });
}

// ── Telegram Auth ─────────────────────────────────────────────────────────
export function useAuthStatus() {
  return useQuery({
    queryKey: ["auth-status"],
    queryFn: () =>
      api.get("/auth/status").then((r) => r.data as { authorized: boolean }),
    refetchInterval: 15_000,
  });
}

export function useSendCode() {
  return useMutation({
    mutationFn: (phone: string) =>
      api
        .post("/auth/send_code", { phone })
        .then((r) => r.data as { phone_code_hash: string }),
  });
}

export function useSignIn() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: {
      phone: string;
      code: string;
      phone_code_hash: string;
    }) =>
      api
        .post("/auth/sign_in", body)
        .then(
          (r) => r.data as { ok: boolean; needs_password?: boolean; authorized?: boolean }
        ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["auth-status"] }),
  });
}

export type UpdateChange = {
  version: string;
  notes: string[];
};

export type AutoUpdateStatus = {
  auto_update_enabled: boolean;
  pending: boolean;
  applying: boolean;
  target_version: string;
  current: string;
  deadline_ts: number;
  seconds_remaining: number;
  changes: UpdateChange[];
  postponed_version: string;
  last_check_at: number;
  check_interval_seconds: number;
  countdown_seconds: number;
  error: string;
};

export type UpdateStatus = {
  current: string;
  latest: string;
  update_available: boolean;
  changes?: UpdateChange[];
  error: string;
  auto?: AutoUpdateStatus;
};

export const useUpdateStatus = () =>
  useQuery({
    queryKey: ["update-status"],
    queryFn: () =>
      api.get("/updates").then((r) => r.data as UpdateStatus),
    // Poll often while a countdown may be running (tray / away case).
    refetchInterval: (query) =>
      query.state.data?.auto?.pending || query.state.data?.auto?.applying ? 1000 : 30_000,
    retry: false,
  });

export const useForceUpdateCheck = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      api.post("/updates/check").then((r) => r.data as UpdateStatus),
    onSuccess: (data) => {
      qc.setQueryData(["update-status"], data);
      if (data?.auto?.pending) {
        toast.success(
          `Update ${data.auto.target_version || data.latest} armed — auto-install countdown started`
        );
      } else if (data?.update_available) {
        toast.info(`Update ${data.latest} available`);
      } else if (data?.error) {
        toast.error(data.error);
      } else {
        toast.success("You are on the latest version");
      }
    },
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};

async function reloadUpdatedScreens() {
  let sawRestart = false;
  for (let attempt = 0; attempt < 40; attempt++) {
    try {
      const response = await fetch("http://127.0.0.1:8765/api/updates", { cache: "no-store" });
      if (response.ok && sawRestart) {
        window.location.replace("http://127.0.0.1:8765/ui/");
        return;
      }
    } catch {
      sawRestart = true;
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  window.location.replace("http://127.0.0.1:8765/ui/");
}

export const useApplyUpdate = () =>
  useMutation({
    mutationFn: () =>
      api
        .post("/updates/apply", {}, { timeout: 180_000 })
        .then((r) => r.data as { ok: boolean; message: string }),
    onSuccess: (d) => {
      if (d?.ok) {
        toast.success(d.message ?? "Update installed");
        void reloadUpdatedScreens();
      } else toast.error(d?.message ?? "Update failed");
    },
    onError: (e: unknown) => toast.error(errMsg(e)),
  });

export const usePostponeUpdate = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      api.post("/updates/postpone").then((r) => r.data as { ok: boolean; auto: AutoUpdateStatus }),
    onSuccess: () => {
      toast.info("Update postponed until the next check (~30 minutes)");
      qc.invalidateQueries({ queryKey: ["update-status"] });
    },
    onError: (e: unknown) => toast.error(errMsg(e)),
  });
};

export function useSignIn2FA() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (password: string) =>
      api.post("/auth/sign_in_2fa", { password }).then((r) => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["auth-status"] }),
  });
}

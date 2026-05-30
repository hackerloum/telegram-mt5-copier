import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";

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
    onSuccess: () => qc.invalidateQueries({ queryKey: ["status"] }),
  });
};
export const useStopCopier = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post("/copier/stop").then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["status"] }),
  });
};
export const useConnectMT5 = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post("/mt5/connect").then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["status"] }),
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
  });
};
export const useRemoveChannel = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.delete(`/channels/${id}`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["channels"] }),
  });
};
export const useSetChannelEnabled = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) =>
      api.patch(`/channels/${id}/enabled`, null, { params: { enabled } }).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["channels"] }),
  });
};
export const useSaveChannelProfiles = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (profiles: unknown[]) => api.put("/channels/profiles", profiles).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["channels"] }),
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
  });
};

// ── Positions ─────────────────────────────────────────────────────────
export const usePositions = () =>
  useQuery({ queryKey: ["positions"], queryFn: () => api.get("/positions").then(r => r.data), refetchInterval: 5000 });
export const useClosePosition = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (ticket: number) => api.post(`/positions/${ticket}/close`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["positions"] }),
  });
};
export const useCloseAll = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post("/positions/close-all").then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["positions"] }),
  });
};
export const useBreakeven = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (ticket: number) => api.post(`/positions/${ticket}/breakeven`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["positions"] }),
  });
};

// ── Settings ──────────────────────────────────────────────────────────
export const useSettings = () =>
  useQuery({ queryKey: ["settings"], queryFn: () => api.get("/settings").then(r => r.data) });
export const useSaveSettings = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api.put("/settings", body).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["settings"] }),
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
  });
};
export const useDeleteSymbol = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sym: string) => api.delete(`/symbols/${sym}`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["symbols"] }),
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
  });
};
export const useDeleteNews = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.delete(`/news/${id}`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["news"] }),
  });
};

// ── Replay ────────────────────────────────────────────────────────────
export const useReplay = () =>
  useMutation({
    mutationFn: (body: { channel: string; limit: number }) =>
      api.post("/replay", body).then(r => r.data),
  });

// ── History / Tools ───────────────────────────────────────────────────
export const useSyncHistory = () =>
  useMutation({ mutationFn: () => api.post("/history/sync").then(r => r.data) });
export const useExportCSV = () =>
  useMutation({ mutationFn: () => api.post("/tools/export").then(r => r.data) });
export const useVPSScript = () =>
  useMutation({ mutationFn: () => api.post("/tools/vps-script").then(r => r.data) });

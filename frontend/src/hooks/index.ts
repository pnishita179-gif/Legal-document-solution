import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { toast } from "sonner";
import { api } from "@/services/api";
import type { Agreement, Brand, Paged, SystemStatus, Taxonomy, User } from "@/types";

export function useDebounce<T>(value: T, ms = 300) {
  const [v, setV] = useState(value);
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t); }, [value, ms]);
  return v;
}

export const useDepartments = () => useQuery({ queryKey: ["departments"], queryFn: () => api.get<{ id: string; name: string; code: string }[]>("/departments"), staleTime: 300_000 });
export const useUsers = (role?: string) => useQuery({
  queryKey: ["users", role ?? "all"], staleTime: 120_000,
  queryFn: () => api.get<Paged<User>>(`/users?page_size=200${role ? `&role=${encodeURIComponent(role)}` : ""}`).then((r) => r.items),
});
export const useSystemStatus = () => useQuery({ queryKey: ["system-status"], queryFn: () => api.get<SystemStatus>("/system/status"), staleTime: 60_000 });
export const useAgreementTypes = () => useQuery({
  queryKey: ["settings"], staleTime: 300_000,
  queryFn: () => api.get<{ settings: { key: string; value: unknown }[] }>("/settings"),
  select: (d) => (d.settings.find((s) => s.key === "agreement.types")?.value as string[]) ?? [],
});
export const useTaxonomy = () => useQuery({ queryKey: ["taxonomy"], queryFn: () => api.get<Taxonomy>("/taxonomy"), staleTime: 600_000 });
export const useApprovers = () => useQuery({ queryKey: ["approvers"], queryFn: () => api.get<string[]>("/clause-bank/approvers"), staleTime: 600_000 });
export const useBrands = () => useQuery({ queryKey: ["brands"], queryFn: () => api.get<Brand[]>("/brands"), staleTime: 60_000 });
export const useAgreementOptions = () => useQuery({
  queryKey: ["agreement-options"], staleTime: 30_000,
  queryFn: () => api.get<Paged<Agreement>>("/agreements?page_size=100&sort=title&order=asc").then((r) => r.items),
});

/** Mutation helper: toasts on success/error and invalidates the given query keys. */
export function useAction<TVars, TRes = unknown>(fn: (v: TVars) => Promise<TRes>, opts: { success?: string | ((r: TRes) => string); invalidate?: QueryKey[]; onSuccess?: (r: TRes) => void; silentError?: boolean } = {}) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (r) => {
      if (opts.success) toast.success(typeof opts.success === "function" ? opts.success(r) : opts.success);
      opts.invalidate?.forEach((k) => qc.invalidateQueries({ queryKey: k }));
      opts.onSuccess?.(r);
    },
    onError: (e: Error) => { if (!opts.silentError) toast.error(e.message); },
  });
}

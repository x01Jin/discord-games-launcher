import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useRef } from "react";
import { bridge } from "../api-client";
import type { UpdateProgressState } from "../api-client";
import { useUiStore } from "../store/ui-store";

const ONE_HOUR = 60 * 60 * 1000;

export function useAppInfo() {
  return useQuery({
    queryKey: ["app-info"],
    queryFn: () => bridge.get_app_info(),
    staleTime: Infinity,
    retry: 0,
  });
}

export function useUpdateStatus() {
  const forceNext = useRef(false);

  const query = useQuery({
    queryKey: ["update-status"],
    queryFn: () => {
      const force = forceNext.current;
      forceNext.current = false;
      return bridge.check_for_update(force);
    },
    staleTime: ONE_HOUR,
    refetchInterval: ONE_HOUR,
    retry: 0,
  });

  const { refetch: refetchFromCache } = query;
  const checkNow = useCallback(() => {
    forceNext.current = true;
    return refetchFromCache();
  }, [refetchFromCache]);

  return { ...query, checkNow };
}

export function useUpdateProgress() {
  return useQuery<UpdateProgressState>({
    queryKey: ["update-progress"],
    queryFn: () => bridge.get_update_state(),
    staleTime: Infinity,
    retry: 0,
  });
}

export function useInstallUpdate() {
  const queryClient = useQueryClient();
  const pushToast = useUiStore((state) => state.pushToast);

  return useMutation({
    mutationFn: () => bridge.install_update(),
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: ["update-progress"] });
      pushToast(result.message, result.ok ? "success" : "error");
    },
    onError: () => pushToast("Could not install the update.", "error"),
  });
}

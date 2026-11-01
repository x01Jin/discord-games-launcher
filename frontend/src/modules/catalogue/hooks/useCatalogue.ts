import {
  useInfiniteQuery,
  useMutation,
  useQueryClient,
  type InfiniteData,
} from "@tanstack/react-query";
import {
  bridge,
  type CatalogueGame,
  type ListGamesResult,
} from "../../../shared/api-client";
import { REFRESH_INTERVAL_MS } from "../../../shared/hooks/useQuests";
import { useUiStore } from "../../../shared/store/ui-store";
import { catalogueService, PAGE_SIZE } from "../services/catalogue-service";

interface CataloguePage {
  games: CatalogueGame[];
  total: number;
  error?: string;
}

export function useCatalogueGames(query: string) {
  const trimmed = query.trim();
  return useInfiniteQuery<
    CataloguePage,
    Error,
    InfiniteData<CataloguePage>,
    readonly unknown[],
    number
  >({
    queryKey: ["catalogue", trimmed] as const,
    initialPageParam: 0,
    queryFn: async ({ pageParam }) => {
      if (trimmed) {
        const result = await catalogueService.search(trimmed);
        return { games: result.games, total: result.games.length, error: result.error };
      }
      const result: ListGamesResult = await catalogueService.list(pageParam);
      return { games: result.games, total: result.total, error: result.error };
    },
    // A refetch replays every loaded page, so deep scroll positions poll
    // slower than the first page does.
    refetchInterval: (query) =>
      (query.state.data?.pages.length ?? 1) > 2 ? 20_000 : REFRESH_INTERVAL_MS,
    getNextPageParam: (lastPage, allPages) => {
      if (trimmed) return undefined;
      const loaded = allPages.reduce((count, page) => count + page.games.length, 0);
      if (lastPage.error) return undefined;
      if (lastPage.games.length === 0) return undefined;
      return loaded < lastPage.total ? loaded : undefined;
    },
    staleTime: 1_000,
  });
}

export function flattenedGames(
  data: InfiniteData<CataloguePage> | undefined,
): CatalogueGame[] {
  if (!data) return [];
  return data.pages.flatMap((page) => page.games);
}

export { PAGE_SIZE };

export function useSyncCatalogue() {
  const queryClient = useQueryClient();
  const pushToast = useUiStore((state) => state.pushToast);

  return useMutation({
    mutationFn: () => bridge.sync_catalogue(),
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: ["catalogue"] });
      void queryClient.invalidateQueries({ queryKey: ["stats"] });
      pushToast(result.message, result.synced ? "success" : "info");
    },
    onError: () => pushToast("Could not sync the catalogue.", "error"),
  });
}

export function useAddGames() {
  const queryClient = useQueryClient();
  const pushToast = useUiStore((state) => state.pushToast);
  const clearSelected = useUiStore((state) => state.clearSelected);

  return useMutation({
    mutationFn: (ids: string[]) =>
      ids.length === 1
        ? catalogueService.addOne(ids[0]).then((result) => ({
            added: result.ok ? 1 : 0,
            failed: result.ok ? 0 : 1,
            message: result.message,
          }))
        : catalogueService.addMany(ids),
    onSuccess: (result) => {
      clearSelected();
      void queryClient.invalidateQueries({ queryKey: ["catalogue"] });
      void queryClient.invalidateQueries({ queryKey: ["library"] });
      void queryClient.invalidateQueries({ queryKey: ["stats"] });
      pushToast(result.message, result.failed ? "error" : "success");
    },
    onError: () => pushToast("Could not add games. Check the backend.", "error"),
  });
}

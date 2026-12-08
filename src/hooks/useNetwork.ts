"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, type ApiUser } from "@/lib/api";
import { HEALTH_POLL_INTERVAL_MS, NETWORK_REQUEST_CONCURRENCY } from "@/lib/constants";
import { createEmptyNetwork, type NetworkData } from "@/lib/network";

type NetworkLoadResult =
  | { key: "facilities"; value: Awaited<ReturnType<typeof api.facilities>> }
  | { key: "medicines"; value: Awaited<ReturnType<typeof api.medicines>> }
  | { key: "stock"; value: Awaited<ReturnType<typeof api.stock>> }
  | { key: "batches"; value: Awaited<ReturnType<typeof api.batches>> }
  | { key: "transfers"; value: Awaited<ReturnType<typeof api.transfers>> }
  | { key: "alerts"; value: Awaited<ReturnType<typeof api.alerts>> }
  | { key: "audit"; value: Awaited<ReturnType<typeof api.auditLogs>> }
  | { key: "credits"; value: Awaited<ReturnType<typeof api.credits>> };

type NetworkRequest = {
  name: string;
  load: () => Promise<NetworkLoadResult>;
};

type UseNetworkOptions = {
  activeRole: ApiUser;
  authReady: boolean;
  authenticatedUser: ApiUser | null;
  demoMode: boolean;
  offline: boolean;
};

type StreamStatus = "connecting" | "live" | "reconnecting" | "paused" | "offline";

export function useNetwork({
  activeRole,
  authReady,
  authenticatedUser,
  demoMode,
  offline,
}: UseNetworkOptions) {
  const [network, setNetwork] = useState<NetworkData>(createEmptyNetwork);
  const [networkLoading, setNetworkLoading] = useState(false);
  const [networkError, setNetworkError] = useState("");
  const [lastRefreshAt, setLastRefreshAt] = useState<Date | null>(null);
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);
  const [streamStatus, setStreamStatus] = useState<StreamStatus>("connecting");
  const [snapshotId, setSnapshotId] = useState("");
  const refreshInFlight = useRef(false);
  const refreshSeq = useRef(0);

  const refreshNetwork = useCallback(async () => {
    if (
      !authReady ||
      (!demoMode && !authenticatedUser) ||
      backendOnline !== true ||
      refreshInFlight.current
    ) {
      return;
    }
    refreshInFlight.current = true;
    setNetworkLoading(true);
    const sequence = ++refreshSeq.current;
    const requests: NetworkRequest[] = [
      {
        name: "facilities",
        load: async () => ({ key: "facilities", value: await api.facilities(activeRole) }),
      },
      {
        name: "medicines",
        load: async () => ({ key: "medicines", value: await api.medicines(activeRole) }),
      },
      { name: "stock", load: async () => ({ key: "stock", value: await api.stock(activeRole) }) },
      {
        name: "batches",
        load: async () => ({ key: "batches", value: await api.batches(activeRole) }),
      },
      {
        name: "transfers",
        load: async () => ({ key: "transfers", value: await api.transfers(activeRole) }),
      },
      {
        name: "alerts",
        load: async () => ({ key: "alerts", value: await api.alerts(activeRole) }),
      },
      {
        name: "audit logs",
        load: async () => ({ key: "audit", value: await api.auditLogs(activeRole) }),
      },
      {
        name: "credit ledger",
        load: async () => ({ key: "credits", value: await api.credits(activeRole) }),
      },
    ];
    const results: (PromiseSettledResult<NetworkLoadResult> | undefined)[] = new Array(
      requests.length,
    );
    let nextRequest = 0;
    const loadRequests = async () => {
      while (nextRequest < requests.length) {
        const index = nextRequest++;
        const [result] = await Promise.allSettled([requests[index].load()]);
        results[index] = result;
      }
    };

    try {
      await Promise.all(Array.from({ length: NETWORK_REQUEST_CONCURRENCY }, () => loadRequests()));
      if (sequence !== refreshSeq.current) return;

      const errors = results.flatMap((result, index) => {
        if (!result || result.status === "fulfilled") return [];
        const message = result.reason instanceof Error ? result.reason.message : "request failed";
        return [`${requests[index].name}: ${message}`];
      });
      setNetwork((previous) =>
        results.reduce((next, result) => {
          if (!result || result.status !== "fulfilled") return next;
          switch (result.value.key) {
            case "facilities":
              return { ...next, facilities: result.value.value };
            case "medicines":
              return { ...next, medicines: result.value.value };
            case "stock":
              return { ...next, stock: result.value.value };
            case "batches":
              return { ...next, batches: result.value.value };
            case "transfers":
              return { ...next, transfers: result.value.value };
            case "alerts":
              return { ...next, alerts: result.value.value };
            case "audit":
              return { ...next, audit: result.value.value };
            case "credits":
              return { ...next, credits: result.value.value };
          }
        }, previous),
      );
      setNetworkError(errors.join(" · "));
      setLastRefreshAt(new Date());

      void api
        .optimizerSolve({ current_date: new Date().toISOString().slice(0, 10) }, activeRole)
        .then((result) => {
          if (sequence !== refreshSeq.current) return;
          setNetwork((previous) => ({ ...previous, optimizer: result }));
          setSnapshotId(result.snapshot_id);
        })
        .catch((error: unknown) => {
          if (sequence !== refreshSeq.current) return;
          const message = error instanceof Error ? error.message : "request failed";
          setNetworkError((previous) =>
            previous ? `${previous} · optimizer: ${message}` : `optimizer: ${message}`,
          );
        });
    } finally {
      if (sequence === refreshSeq.current) {
        refreshInFlight.current = false;
        setNetworkLoading(false);
      }
    }
  }, [activeRole, authReady, authenticatedUser, backendOnline, demoMode]);

  useEffect(() => {
    refreshInFlight.current = false;
  }, [activeRole, backendOnline]);
  useEffect(() => {
    void refreshNetwork();
  }, [refreshNetwork]);
  useEffect(() => {
    if (backendOnline === false) setNetwork(createEmptyNetwork());
  }, [backendOnline]);

  useEffect(() => {
    if (!authReady || (!demoMode && !authenticatedUser)) return;
    let mounted = true;
    const check = async () => {
      try {
        await api.health(activeRole);
        if (mounted) setBackendOnline(true);
      } catch {
        if (mounted) setBackendOnline(false);
      }
    };
    void check();
    const timer = window.setInterval(check, HEALTH_POLL_INTERVAL_MS);
    return () => {
      mounted = false;
      window.clearInterval(timer);
    };
  }, [activeRole, authReady, authenticatedUser, demoMode]);

  useEffect(() => {
    if (!authReady || (!demoMode && !authenticatedUser)) return;
    if (!backendOnline || offline) {
      setStreamStatus(offline ? "paused" : "offline");
      return;
    }
    setStreamStatus("connecting");
    const controller = new AbortController();
    void api
      .streamUpdates(activeRole, controller.signal, (event) => {
        setStreamStatus("live");
        if (event === "update") void refreshNetwork();
      })
      .catch(() => {
        if (!controller.signal.aborted) setStreamStatus("reconnecting");
      });
    return () => controller.abort();
  }, [activeRole, authReady, authenticatedUser, backendOnline, demoMode, offline, refreshNetwork]);

  return {
    network,
    networkLoading,
    networkError,
    lastRefreshAt,
    backendOnline,
    streamStatus,
    snapshotId,
    refreshNetwork,
  };
}

"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import type { User } from "@supabase/supabase-js";
import type { ApiUser } from "@/lib/api";
import { sessionIdentity } from "@/lib/auth";
import { ROLE_OPTIONS, type DisplayRole } from "@/lib/constants";
import { getSupabaseClient, isDemoAuthEnabled } from "@/lib/supabase";

type AuthSession = {
  demoMode: boolean;
  authReady: boolean;
  authConfigured: boolean;
  authenticatedUser: ApiUser | null;
  accountEmail: string;
  authError: string;
  activeRole: DisplayRole;
  activeName: string;
};

export function useAuthSession(role: number): AuthSession {
  const router = useRouter();
  const demoMode = isDemoAuthEnabled;
  const [authReady, setAuthReady] = useState(demoMode);
  const [authConfigured, setAuthConfigured] = useState(demoMode);
  const [authenticatedUser, setAuthenticatedUser] = useState<ApiUser | null>(null);
  const [accountEmail, setAccountEmail] = useState("");
  const [authError, setAuthError] = useState("");

  const activeRole = useMemo<DisplayRole>(() => {
    if (demoMode) return ROLE_OPTIONS[role];
    const user = authenticatedUser ?? ROLE_OPTIONS[0];
    return {
      ...user,
      label: user.role.replaceAll("_", " "),
      initials: (accountEmail.split("@")[0] || "US").slice(0, 2).toUpperCase(),
    };
  }, [accountEmail, authenticatedUser, demoMode, role]);
  const activeName = demoMode ? activeRole.id.replaceAll("_", " ") : accountEmail || activeRole.id;

  useEffect(() => {
    if (demoMode) return;
    const client = getSupabaseClient();
    if (!client) {
      setAuthConfigured(false);
      setAuthReady(true);
      return;
    }

    let mounted = true;
    const applyUser = (user: User | null) => {
      if (!mounted) return;
      setAuthenticatedUser(user ? sessionIdentity(user) : null);
      setAccountEmail(user?.email ?? "");
      setAuthReady(true);
    };
    const {
      data: { subscription },
    } = client.auth.onAuthStateChange((_event, session) => {
      applyUser(session?.user ?? null);
      setAuthError("");
    });
    void client.auth.getSession().then(({ data, error }) => {
      if (!mounted) return;
      if (error) {
        setAuthError(error.message);
        setAuthReady(true);
        return;
      }
      applyUser(data.session?.user ?? null);
      setAuthError("");
    });
    setAuthConfigured(true);

    return () => {
      mounted = false;
      subscription.unsubscribe();
    };
  }, [demoMode]);

  useEffect(() => {
    if (!demoMode && authReady && authConfigured && !authenticatedUser) {
      router.replace("/login");
    }
  }, [authConfigured, authReady, authenticatedUser, demoMode, router]);

  return {
    demoMode,
    authReady,
    authConfigured,
    authenticatedUser,
    accountEmail,
    authError,
    activeRole,
    activeName,
  };
}

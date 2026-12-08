import type { User } from "@supabase/supabase-js";
import type { ApiUser, UserRole } from "@/lib/api";

const VALID_ROLES: ReadonlySet<string> = new Set(["admin", "district_officer", "pharmacist"]);

/** Map a Supabase user to the RBAC identity understood by the API. */
export function sessionIdentity(user: User): ApiUser {
  const candidate = user.app_metadata.role;
  const role: UserRole =
    typeof candidate === "string" && VALID_ROLES.has(candidate)
      ? (candidate as UserRole)
      : "pharmacist";
  return { id: user.id, role };
}

import { ChevronDown } from "lucide-react";
import { Button } from "@/components/ui/primitives";
import { ROLE_OPTIONS, type DisplayRole } from "@/lib/constants";

type IdentityMenuProps = {
  demoMode: boolean;
  role: number;
  activeRole: DisplayRole;
  accountEmail: string;
  onRoleChange: (role: number) => void;
  onSignOut: () => void;
};

/** Demo role switcher in local mode; signed-in account menu in production. */
export function IdentityMenu({
  demoMode,
  role,
  activeRole,
  accountEmail,
  onRoleChange,
  onSignOut,
}: IdentityMenuProps) {
  if (demoMode) {
    return (
      <div className="role-switch">
        <span className="role-label">ACTING AS</span>
        <select
          aria-label="Switch role"
          value={role}
          onChange={(event) => onRoleChange(Number(event.target.value))}
        >
          {ROLE_OPTIONS.map((option, index) => (
            <option key={option.id} value={index}>
              {option.id} · {option.label}
            </option>
          ))}
        </select>
        <small className="role-demo-note">Simulated demo identity</small>
        <span className="avatar avatar-small">{activeRole.initials}</span>
        <ChevronDown size={14} />
      </div>
    );
  }

  return (
    <div className="identity-menu">
      <span>
        <strong>{accountEmail}</strong>
        <small>{activeRole.label}</small>
      </span>
      <Button variant="outline" size="sm" onClick={onSignOut}>
        Sign out
      </Button>
    </div>
  );
}

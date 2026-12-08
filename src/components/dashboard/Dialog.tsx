"use client";
import { useState } from "react";
import { ArrowLeftRight, ArrowRight, ShieldAlert, X } from "lucide-react";
import { Button } from "@/components/ui/primitives";
import { api, type ApiUser, type TransferProposal, type TransferRecord } from "@/lib/api";
import { isAuthorizedApprover, POLICY_REASON_CODES, ROLE_OPTIONS } from "@/lib/constants";

function policyReasonCode(reason: string | null | undefined): string {
  if (!reason) return "";
  let value: unknown;
  try {
    value = JSON.parse(reason);
  } catch (cause) {
    if (cause instanceof SyntaxError) return "";
    throw cause;
  }
  if (typeof value !== "object" || value === null || Array.isArray(value)) return "";
  const reasonCode = Reflect.get(value, "reason_code");
  return typeof reasonCode === "string" ? reasonCode : "";
}

export function Dialog({
  type,
  proposal,
  blockedTransfer,
  optimizerRunId,
  user,
  demoMode,
  onClose,
  onDone,
}: {
  type: "signoff" | "confirm";
  proposal: TransferProposal | null;
  blockedTransfer: TransferRecord | null;
  optimizerRunId: string;
  user: ApiUser;
  demoMode: boolean;
  onClose: () => void;
  onDone: (message: string) => Promise<void>;
}) {
  const [checked, setChecked] = useState(false);
  const [approverA, setApproverA] = useState("user_dist_1");
  const [approverB, setApproverB] = useState("user_admin_1");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const distinct = approverA !== approverB;
  const canOverride = isAuthorizedApprover(user.role);
  const reasonCode = policyReasonCode(blockedTransfer?.reason);
  const run = async () => {
    if (!checked) return;
    setBusy(true);
    setError("");
    try {
      if (type === "confirm") {
        if (!proposal)
          throw new Error("Choose a live optimizer proposal before confirming a transfer.");
        if (!optimizerRunId)
          throw new Error("The optimizer run is missing; refresh proposals before confirming.");
        const transfer = await api.createTransfer(
          {
            from_facility_id: proposal.from_id,
            to_facility_id: proposal.to_id,
            medicine_id: proposal.medicine_id,
            quantity: proposal.qty_units,
            packs: proposal.packs,
            batch_id: proposal.batch_id,
            optimizer_run_id: optimizerRunId,
            proposal_id: proposal.transfer_id,
            reason: `Confirmed optimizer proposal ${proposal.transfer_id}`,
          },
          user,
        );
        await api.approveTransfer(transfer.transfer_id, "confirmed_optimizer_proposal", user);
        await onDone(`Transfer ${transfer.transfer_id} created and approved.`);
      } else {
        if (!blockedTransfer) throw new Error("Choose a persisted policy-blocked transfer.");
        if (!demoMode && !canOverride)
          throw new Error(
            "A District Officer or Admin account is required to approve this policy override.",
          );
        if (demoMode && !distinct) throw new Error("Two different users must sign off.");
        if (!POLICY_REASON_CODES.some((code) => code === reasonCode))
          throw new Error("The transfer has no recognized policy reason to override.");
        if (demoMode) {
          const first = ROLE_OPTIONS.find((option) => option.id === approverA);
          const second = ROLE_OPTIONS.find((option) => option.id === approverB);
          if (!first || !second)
            throw new Error("Both authorized approver identities must be selected.");
          const waiting = await api.overridePolicy(blockedTransfer.transfer_id, reasonCode, first);
          if (waiting.status !== "awaiting_second_approval")
            throw new Error("First approval did not enter the expected pending state.");
          const completed = await api.overridePolicy(
            blockedTransfer.transfer_id,
            reasonCode,
            second,
          );
          await onDone(
            completed.status === "approved"
              ? `Transfer ${blockedTransfer.transfer_id} approved with two distinct sign-offs.`
              : "Second sign-off was not completed.",
          );
        } else {
          const result = await api.overridePolicy(blockedTransfer.transfer_id, reasonCode, user);
          await onDone(
            result.status === "approved"
              ? `Transfer ${blockedTransfer.transfer_id} approved with two distinct sign-offs.`
              : `Approval recorded. A second authorized user must sign in and review transfer ${blockedTransfer.transfer_id}.`,
          );
        }
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div
      className="dialog-overlay"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section className="dialog" role="dialog" aria-modal="true" aria-labelledby="dialog-title">
        <button className="dialog-close" onClick={onClose} aria-label="Close">
          <X size={17} />
        </button>
        <div className={`dialog-icon ${type === "signoff" ? "dialog-amber" : "dialog-blue"}`}>
          {type === "signoff" ? <ShieldAlert size={20} /> : <ArrowLeftRight size={20} />}
        </div>
        <div className="eyebrow">
          {type === "signoff" ? "DUAL AUTHORIZATION" : "TRANSFER CONFIRMATION"}
        </div>
        <h2 id="dialog-title">
          {type === "signoff" ? "Review policy override" : "Confirm whole-pack transfer"}
        </h2>
        <p>
          {type === "signoff"
            ? demoMode
              ? "Two distinct demo identities will approve this recorded policy exception."
              : "This records one approval from your signed-in account. A second authorized user must sign in and review separately."
            : proposal
              ? `Confirm ${proposal.packs} packs (${proposal.qty_units} units) from ${proposal.from_code} to ${proposal.to_code}.`
              : "Select a current optimizer proposal before confirming a transfer."}
        </p>
        <div className="dialog-detail">
          <div>
            <span>PROPOSAL</span>
            <b className="mono">
              {type === "signoff"
                ? (blockedTransfer?.transfer_id ?? "—")
                : (proposal?.transfer_id ?? "—")}
            </b>
          </div>
          <div>
            <span>SNAPSHOT ID</span>
            <b className="mono">{proposal?.snapshot_id ?? blockedTransfer?.snapshot_id ?? "—"}</b>
          </div>
          <div>
            <span>MILP RUN</span>
            <b className="mono">
              {proposal?.milp_run_timestamp ?? blockedTransfer?.milp_run_id ?? "—"}
            </b>
          </div>
          <div>
            <span>POLICY REASON / QUANTITY</span>
            <b className="mono">
              {type === "signoff"
                ? reasonCode || "No reason code"
                : proposal
                  ? `${proposal.packs} packs · ${proposal.qty_units} units`
                  : "No proposal"}
            </b>
          </div>
        </div>
        {type === "signoff" && demoMode && (
          <div className="signoff-approvers">
            <label>
              APPROVER 1
              <select value={approverA} onChange={(event) => setApproverA(event.target.value)}>
                {ROLE_OPTIONS.filter((option) => option.role !== "pharmacist").map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.id} · {option.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              APPROVER 2
              <select value={approverB} onChange={(event) => setApproverB(event.target.value)}>
                {ROLE_OPTIONS.filter((option) => option.role !== "pharmacist").map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.id} · {option.label}
                  </option>
                ))}
              </select>
            </label>
            {!distinct && <small>Approvers must be two different users.</small>}
          </div>
        )}
        {type === "signoff" && !demoMode && !canOverride && (
          <p className="warning-text">
            A District Officer or Admin account is required to sign off.
          </p>
        )}
        <label className="confirm-checkbox">
          <input
            type="checkbox"
            checked={checked}
            onChange={(event) => setChecked(event.target.checked)}
          />
          <span>
            {type === "signoff"
              ? "I reviewed this policy exception and authorize this approval."
              : "I reviewed the route, batch, and whole-pack quantity; proceed with the API action."}
          </span>
        </label>
        {error && (
          <p className="error-message" role="alert">
            {error}
          </p>
        )}
        <div className="dialog-actions">
          <Button variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button
            disabled={
              !checked ||
              busy ||
              (type === "confirm" && !proposal) ||
              (type === "signoff" &&
                (!blockedTransfer || (demoMode && !distinct) || (!demoMode && !canOverride)))
            }
            onClick={run}
          >
            {busy
              ? "Submitting…"
              : type === "signoff"
                ? demoMode
                  ? "Record two approvals"
                  : "Record approval"
                : "Confirm & approve"}{" "}
            <ArrowRight size={14} />
          </Button>
        </div>
        <div className="dialog-foot mono">confirmed=True · live backend request · {user.id}</div>
      </section>
    </div>
  );
}

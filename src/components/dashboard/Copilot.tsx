"use client";
import { useState, type FormEvent } from "react";
import { ArrowRight, ArrowUpRight, Database, PanelRightClose, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/primitives";
import { api, type ApiUser } from "@/lib/api";

export function Copilot({
  onClose,
  notify,
  user,
  runId,
  snapshotId,
  milpTimestamp,
}: {
  onClose: () => void;
  notify: (s: string) => void;
  user: ApiUser;
  runId: string;
  snapshotId: string;
  milpTimestamp: string;
}) {
  const [question, setQuestion] = useState("");
  const [action, setAction] = useState<"query" | "what_if">("query");
  const [scenario, setScenario] = useState<
    "monsoon" | "supplier_delay" | "demand_surge" | "cold_chain_loss"
  >("monsoon");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState("");
  const [error, setError] = useState("");
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!question.trim() || busy) return;
    if (!runId || !snapshotId || !milpTimestamp) {
      setError("A live optimizer run is required before asking the Copilot.");
      return;
    }
    if (action !== "query" && !confirmed) {
      setError("Check the confirmation box before running a what-if action.");
      return;
    }
    setBusy(true);
    setError("");
    setAnswer("");
    try {
      const result = await api.copilotQuery(
        {
          query: question.trim(),
          action,
          run_id: runId,
          confirmed,
          ...(action === "what_if" ? { scenario } : {}),
        },
        user,
      );
      setAnswer(result.answer);
      notify(
        action === "query"
          ? "Copilot response loaded."
          : "Confirmed what-if completed and audited.",
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Copilot request failed.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <aside className="copilot-drawer">
      <div className="copilot-header">
        <div className="copilot-brand">
          <div className="copilot-spark">
            <Sparkles size={16} />
          </div>
          <span>
            <strong>Pulse assistant</strong>
            <small>API connected · snapshot locked</small>
          </span>
        </div>
        <button className="icon-plain" aria-label="Close assistant" onClick={onClose}>
          <PanelRightClose size={18} />
        </button>
      </div>
      <div className="copilot-context">
        <Database size={14} />
        <span>
          Snapshot <b className="mono">{snapshotId || "Not available"}</b>
          <small className="mono">MILP run {milpTimestamp || "Not available"}</small>
        </span>
      </div>
      <div className="copilot-messages">
        <div className="suggested-questions">
          <small>QUICK QUESTIONS</small>
          {[
            "Summarize network risk",
            "Which forecast fallback was used?",
            "Explain the current proposal",
          ].map((q) => (
            <button key={q} onClick={() => setQuestion(q)}>
              {q}
              <ArrowUpRight size={13} />
            </button>
          ))}
        </div>
        {answer && (
          <div className="assistant-reply">
            <Sparkles size={13} />
            {answer}
          </div>
        )}
        {error && (
          <p className="error-message" role="alert">
            {error}
          </p>
        )}
      </div>
      <form className="copilot-input" onSubmit={submit}>
        <label className="field-label">
          Request type
          <select
            value={action}
            onChange={(event) => setAction(event.target.value as typeof action)}
          >
            <option value="query">Read-only query</option>
            <option value="what_if">What-if simulation</option>
          </select>
        </label>
        {action === "what_if" && (
          <>
            <label className="field-label">
              Scenario
              <select
                value={scenario}
                onChange={(event) => setScenario(event.target.value as typeof scenario)}
              >
                <option value="monsoon">Monsoon</option>
                <option value="supplier_delay">Supplier delay</option>
                <option value="demand_surge">Demand surge</option>
                <option value="cold_chain_loss">Cold-chain loss</option>
              </select>
            </label>
            <label className="confirm-checkbox">
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(event) => setConfirmed(event.target.checked)}
              />
              <span>I confirm this snapshot-stamped what-if action.</span>
            </label>
          </>
        )}
        <input
          placeholder="Ask about this snapshot…"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
        />
        <Button
          type="submit"
          disabled={busy || !question.trim() || (action !== "query" && !confirmed)}
        >
          {busy ? "Working…" : action === "query" ? "Ask" : "Confirm & run"}
          <ArrowRight size={14} />
        </Button>
      </form>
    </aside>
  );
}

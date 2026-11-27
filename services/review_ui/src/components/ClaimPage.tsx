import { useEffect, useState } from "react";
import { api, type ClaimView } from "../api/client";
import { ConfidenceBadge } from "./ConfidenceBadge";
import { DecisionForm } from "./DecisionForm";

export function ClaimPage({ claimId, onBack }: { claimId: string; onBack: () => void }) {
  const [claim, setClaim] = useState<ClaimView | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    api.claim(claimId).then(setClaim).catch((e: Error) => setMessage(e.message));
  }, [claimId]);

  if (!claim) return <p>{message ?? "Loading…"}</p>;
  const rec = claim.recommendation;
  const awaiting = claim.status === "IN_REVIEW" || claim.status === "QA_SAMPLED";

  return (
    <div>
      <button onClick={onBack}>← Queue</button>
      <h2>{claim.claim_id} <small>({claim.status})</small></h2>
      <p>Policy {claim.policy_number} · reported {claim.reported_date} · {claim.cat_event_code}</p>

      <h3>Agent recommendation</h3>
      {rec ? (
        <div>
          <p><strong>{rec.route}</strong> / <strong>{rec.coverage_position}</strong> — cites {rec.cited_clauses.join(", ")}</p>
          <p>{rec.rationale}</p>
          <ul>
            {rec.gate_results.map((g) => (
              <li key={g.name}>{g.passed ? "✅" : "❌"} {g.name}: {g.detail}</li>
            ))}
          </ul>
        </div>
      ) : (
        <p>No recommendation (agent escalated).</p>
      )}

      <h3>Rule checks</h3>
      <ul>
        {claim.checks.map((c) => (
          <li key={c.check_id}>{c.passed ? "✅" : "🚩"} {c.check_id}: {c.reason}</li>
        ))}
      </ul>

      <h3>Extracted fields</h3>
      <table>
        <tbody>
          {claim.fields.map((f) => (
            <tr key={f.field_name}>
              <td>{f.field_name}</td>
              <td>{JSON.stringify(f.value)}</td>
              <td><ConfidenceBadge agreement={f.agreement} /></td>
            </tr>
          ))}
        </tbody>
      </table>

      {awaiting && (
        <>
          <h3>Decision</h3>
          <DecisionForm
            defaultRoute={rec?.route ?? "DESK"}
            defaultCoverage={rec?.coverage_position ?? "NEEDS_INFO"}
            onSubmit={(d) =>
              api.decide(claim.claim_id, d)
                .then((r) => setMessage(`Recorded: ${r.status}`))
                .catch((e: Error) => setMessage(e.message))
            }
          />
        </>
      )}
      {message && <p role="status">{message}</p>}
    </div>
  );
}

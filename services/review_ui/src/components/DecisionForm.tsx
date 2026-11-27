import { useState } from "react";
import { COVERAGES, ROUTES, type CoveragePosition, type DecisionInput, type Route } from "../api/client";

type Props = {
  defaultRoute: Route;
  defaultCoverage: CoveragePosition;
  onSubmit: (decision: DecisionInput) => void;
};

export function DecisionForm({ defaultRoute, defaultCoverage, onSubmit }: Props) {
  const [action, setAction] = useState<DecisionInput["action"]>("APPROVE");
  const [route, setRoute] = useState<Route>(defaultRoute);
  const [coverage, setCoverage] = useState<CoveragePosition>(defaultCoverage);
  const [reason, setReason] = useState("");
  const valid = reason.trim().length >= 3;

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) onSubmit({ action, final_route: route, final_coverage: coverage, reason: reason.trim() });
      }}
      style={{ display: "grid", gap: 8, maxWidth: 420 }}
    >
      <label>
        Action{" "}
        <select value={action} onChange={(e) => setAction(e.target.value as DecisionInput["action"])}>
          <option value="APPROVE">APPROVE</option>
          <option value="OVERRIDE">OVERRIDE</option>
        </select>
      </label>
      <label>
        Route{" "}
        <select value={route} onChange={(e) => setRoute(e.target.value as Route)}>
          {ROUTES.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
      </label>
      <label>
        Coverage{" "}
        <select value={coverage} onChange={(e) => setCoverage(e.target.value as CoveragePosition)}>
          {COVERAGES.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </label>
      <label>
        Reason (required){" "}
        <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={3} />
      </label>
      <button type="submit" disabled={!valid}>Record decision</button>
    </form>
  );
}

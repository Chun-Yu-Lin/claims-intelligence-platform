import { useEffect, useState } from "react";
import { api, type QueueItem } from "../api/client";

export function QueuePage({ onOpen }: { onOpen: (claimId: string) => void }) {
  const [items, setItems] = useState<QueueItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.queue().then(setItems).catch((e: Error) => setError(e.message));
  }, []);

  if (error) return <p role="alert">Could not load queue: {error}</p>;
  if (!items) return <p>Loading…</p>;
  if (items.length === 0) return <p>No claims awaiting review.</p>;
  return (
    <table>
      <thead>
        <tr><th>Claim</th><th>Status</th><th>Reported</th><th>Agent route</th><th>Agent coverage</th></tr>
      </thead>
      <tbody>
        {items.map((q) => (
          <tr key={q.claim_id}>
            <td><button onClick={() => onOpen(q.claim_id)}>{q.claim_id}</button></td>
            <td>{q.status}</td>
            <td>{q.reported_date}</td>
            <td>{q.route ?? "—"}</td>
            <td>{q.coverage_position ?? "—"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

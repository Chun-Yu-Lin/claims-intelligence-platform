import { useState } from "react";
import { ClaimPage } from "./components/ClaimPage";
import { QueuePage } from "./components/QueuePage";

export function App() {
  const [selected, setSelected] = useState<string | null>(null);
  return (
    <main style={{ fontFamily: "system-ui, sans-serif", padding: 16, maxWidth: 960, margin: "0 auto" }}>
      <h1>Claims review</h1>
      {selected ? (
        <ClaimPage claimId={selected} onBack={() => setSelected(null)} />
      ) : (
        <QueuePage onOpen={setSelected} />
      )}
    </main>
  );
}

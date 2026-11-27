const RUNS = 3;

export function ConfidenceBadge({ agreement }: { agreement: number }) {
  const agreeing = Math.round(agreement * RUNS);
  const level = agreement >= 1 ? "high" : "low";
  const style = {
    padding: "1px 6px",
    borderRadius: 4,
    fontSize: 12,
    background: level === "high" ? "#d1fadf" : "#fef0c7",
  };
  return (
    <span data-level={level} style={style}>
      {agreeing}/{RUNS} agree
    </span>
  );
}

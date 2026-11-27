import { render, screen } from "@testing-library/react";
import { ConfidenceBadge } from "./ConfidenceBadge";

test("full agreement is labelled high", () => {
  render(<ConfidenceBadge agreement={1} />);
  expect(screen.getByText("3/3 agree")).toHaveAttribute("data-level", "high");
});

test("partial agreement is labelled low", () => {
  render(<ConfidenceBadge agreement={2 / 3} />);
  expect(screen.getByText("2/3 agree")).toHaveAttribute("data-level", "low");
});

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DecisionForm } from "./DecisionForm";

test("submit is disabled until a reason is given, then sends the decision", async () => {
  const onSubmit = vi.fn();
  render(<DecisionForm defaultRoute="DESK" defaultCoverage="NOT_COVERED" onSubmit={onSubmit} />);
  const button = screen.getByRole("button", { name: /record decision/i });
  expect(button).toBeDisabled();

  await userEvent.selectOptions(screen.getByLabelText(/action/i), "OVERRIDE");
  await userEvent.selectOptions(screen.getByLabelText(/route/i), "SIU");
  await userEvent.type(screen.getByLabelText(/reason/i), "Invoice looks altered");
  expect(button).toBeEnabled();
  await userEvent.click(button);

  expect(onSubmit).toHaveBeenCalledWith({
    action: "OVERRIDE",
    final_route: "SIU",
    final_coverage: "NOT_COVERED",
    reason: "Invoice looks altered",
  });
});

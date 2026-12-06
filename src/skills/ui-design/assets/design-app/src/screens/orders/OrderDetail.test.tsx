import { act, fireEvent, render, screen } from "@testing-library/react";
import { StrictMode } from "react";
import { ApiError } from "../../contract/orders";
import { createMockOrdersApi, type MockApiOptions } from "../../mocks/api";
import { readyOrders } from "../../mocks/orders";
import { OrderDetail } from "./OrderDetail";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

async function advance(ms: number) {
  await act(() => vi.advanceTimersByTimeAsync(ms));
}

function show(id: string, options: Partial<MockApiOptions> = {}, onBack = vi.fn()) {
  const api = createMockOrdersApi({ orders: readyOrders(), ...options });
  render(
    <StrictMode>
      <OrderDetail api={api} id={id} onBack={onBack} />
    </StrictMode>,
  );
  return onBack;
}

describe("OrderDetail", () => {
  it("shows the order with its lines and total", async () => {
    const order = readyOrders()[0];
    show(order?.id ?? "");
    expect(screen.getByRole("status", { name: "Loading the order" })).toBeInTheDocument();
    await advance(400);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(`Order #${order?.number}`);
    expect(screen.getByRole("list", { name: "Lines" }).children).toHaveLength(
      order?.lines.length ?? 0,
    );
  });

  it("tells a missing order from a failed load", async () => {
    const onBack = show("ord_none");
    await advance(400);
    expect(screen.getByRole("alert")).toHaveTextContent("This order does not exist");
    fireEvent.click(screen.getByRole("button", { name: "Back to all orders" }));
    expect(onBack).toHaveBeenCalled();
  });

  it("retries a failed load", async () => {
    const unavailable = new ApiError(503, "unavailable", "unavailable", true);
    const order = readyOrders()[0];
    show(order?.id ?? "", { failure: (answer) => (answer === 0 ? unavailable : undefined) });
    await advance(400);
    expect(screen.getByRole("alert")).toHaveTextContent("The order did not load");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await advance(400);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(`Order #${order?.number}`);
  });

  it("shows and announces a status that changes while it is open", async () => {
    const pending = readyOrders().find((order) => order.status === "pending");
    show(pending?.id ?? "", { live: { everyMs: 1_000, connectMs: 100 } });
    await advance(400);
    expect(screen.getByText("Pending")).toBeInTheDocument();
    await advance(100 + 2_000);
    expect(screen.getByText("Paid just now")).toBeInTheDocument();
    expect(screen.getByText("Paid").closest("[role=status]")).not.toBeNull();
  });
});

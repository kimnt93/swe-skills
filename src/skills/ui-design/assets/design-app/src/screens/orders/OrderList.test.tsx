import { act, fireEvent, render, screen } from "@testing-library/react";
import { StrictMode } from "react";
import { ApiError } from "../../contract/orders";
import { createMockOrdersApi, type MockApiOptions } from "../../mocks/api";
import { largeOrders, readyOrders } from "../../mocks/orders";
import { OrderList, SETTLE_MS, SLOW_MS } from "./OrderList";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

async function advance(ms: number) {
  await act(() => vi.advanceTimersByTimeAsync(ms));
}

function show(options: Partial<MockApiOptions>, onOpen = vi.fn()) {
  const api = createMockOrdersApi({ orders: readyOrders(), ...options });
  render(
    <StrictMode>
      <OrderList api={api} onOpen={onOpen} />
    </StrictMode>,
  );
  return onOpen;
}

const rows = () => screen.getAllByRole("listitem");

describe("OrderList", () => {
  it("shows placeholders, then the first page, then opens the live feed", async () => {
    show({ live: { everyMs: 60_000 } });
    expect(screen.getByRole("status", { name: "Loading orders" })).toBeInTheDocument();
    await advance(400);
    expect(rows()).toHaveLength(24);
    expect(screen.getByText("24 orders")).toBeInTheDocument();
    expect(screen.getByText("Connecting…")).toBeInTheDocument();
    await advance(300);
    expect(screen.getByText("Live")).toBeInTheDocument();
  });

  it("says it is still loading after 3 seconds", async () => {
    show({ latencyMs: 10_000 });
    await advance(SLOW_MS - 1);
    expect(screen.queryByText("Still loading")).not.toBeInTheDocument();
    await advance(1);
    expect(screen.getByText("Still loading")).toBeInTheDocument();
  });

  it("shows a failed load and recovers on retry", async () => {
    const unavailable = new ApiError(503, "unavailable", "unavailable", true);
    show({ failure: (answer) => (answer === 0 ? unavailable : undefined) });
    await advance(400);
    expect(screen.getByRole("alert")).toHaveTextContent("Orders did not load");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("status", { name: "Loading orders" })).toBeInTheDocument();
    await advance(400);
    expect(rows()).toHaveLength(24);
  });

  it("offers no retry when the API says it will not help", async () => {
    const broken = new ApiError(500, "internal", "internal", false);
    show({ failure: () => broken });
    await advance(400);
    expect(screen.getByRole("alert")).toHaveTextContent("Orders cannot be shown");
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("applies each live message once, marks it, and settles", async () => {
    show({ live: { everyMs: 1_000, connectMs: 100, repeatEvery: 3, limit: 3 } });
    await advance(400);
    await advance(100 + 3_000);
    expect(screen.getByText("26 orders · 2 new, 1 updated just now")).toBeInTheDocument();
    expect(screen.getAllByText("New")).toHaveLength(2);
    expect(screen.getAllByText("Updated")).toHaveLength(1);
    expect(rows()).toHaveLength(26);
    await advance(SETTLE_MS);
    expect(screen.queryByText("New")).not.toBeInTheDocument();
  });

  it("loads the next page on request", async () => {
    show({ orders: largeOrders() });
    await advance(400);
    expect(screen.getByText("Showing 50 of 2,000 orders")).toBeInTheDocument();
    // By text: a role with a name computes the name and styles of all 50 rows, 1 s each time on a busy machine.
    fireEvent.click(screen.getByText("Show 50 more orders", { selector: "button" }));
    expect(screen.getByText("Loading…", { selector: "button" })).toBeDisabled();
    await advance(400);
    expect(screen.getByText("Showing 100 of 2,000 orders")).toBeInTheDocument();
  });

  it("opens the order a row names", async () => {
    const onOpen = show({});
    await advance(400);
    const first = readyOrders()[0];
    fireEvent.click(screen.getByRole("button", { name: new RegExp(`#${first?.number} `) }));
    expect(onOpen).toHaveBeenCalledWith(first?.id);
  });
});

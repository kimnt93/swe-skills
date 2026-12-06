import { useState } from "react";
import { isScenario, scenarios, type ScenarioName } from "../mocks/scenarios";
import { Notice, Screen } from "../primitives";
import { OrderDetail } from "../screens/orders/OrderDetail";
import { OrderList } from "../screens/orders/OrderList";
import { navigate } from "./router";

// The clickable prototype: the screens with their behaviour on a mock API. ?scenario=<name> picks
// the API (src/mocks/scenarios.ts) and stays in the address while you click through.

export function Prototype({ path, search }: { path: string; search: string }) {
  const asked = new URLSearchParams(search).get("scenario") ?? "ready";
  const scenario = isScenario(asked) ? asked : "ready";
  return <Scenario key={scenario} scenario={scenario} path={path} />;
}

function Scenario({ scenario, path }: { scenario: ScenarioName; path: string }) {
  const [api] = useState(() => scenarios[scenario]());
  const query = scenario === "ready" ? "" : `?scenario=${scenario}`;
  const home = () => navigate(`/${query}`);
  const [section, id, ...rest] = path.split("/").filter(Boolean);
  if (section === undefined) {
    return <OrderList api={api} onOpen={(order) => navigate(`/orders/${order}${query}`)} />;
  }
  if (section === "orders" && id !== undefined && rest.length === 0) {
    return <OrderDetail key={id} api={api} id={id} onBack={home} />;
  }
  return (
    <Screen title="Page not found">
      <Notice
        tone="danger"
        title="Nothing is at this address"
        action={{ label: "Go to the orders", onPress: home }}
      >
        The prototype has the order list, each order, and the gallery at /gallery.
      </Notice>
    </Screen>
  );
}

import { screen, userEvent } from "@testing-library/react-native";
import { renderRouter } from "expo-router/testing-library";

import Index from "./app/index";
import Quote from "./app/quote";
import { Providers } from "./src/test/providers";

jest.mock("./src/api", () => {
  const { createClient } = jest.requireActual("./src/api/client");
  const { createMockFetch } = jest.requireActual("./src/api/mock");
  return { api: createClient("", createMockFetch("", 0)) };
});
jest.mock("./src/storage/token", () => ({ readToken: jest.fn(async () => null), saveToken: jest.fn(), clearToken: jest.fn() }));

test("the prices open at the start and the button leads to the quote", async () => {
  await renderRouter({ index: Index, quote: Quote }, { wrapper: Providers });
  expect(await screen.findByText("Widget")).toBeOnTheScreen();
  const user = userEvent.setup();
  await user.press(screen.getByRole("button", { name: "Get a quote" }));
  expect(await screen.findByLabelText("Quantity")).toBeOnTheScreen();
});

test("a deep link opens the quote screen directly", async () => {
  await renderRouter({ index: Index, quote: Quote }, { initialUrl: "/quote", wrapper: Providers });
  expect(await screen.findByLabelText("Quantity")).toBeOnTheScreen();
});

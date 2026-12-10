import { fireEvent, screen } from "@testing-library/react-native";

import { createMockFetch } from "../api/mock";
import { createClient } from "../api/client";
import { renderWithQuery } from "../test/render";
import { QuoteScreen } from "./QuoteScreen";

const mockPost = jest.fn();
jest.mock("../api", () => ({ api: { post: (path: string, body: unknown) => mockPost(path, body) } }));

const real = createClient("", createMockFetch("", 0));
beforeEach(() => {
  mockPost.mockReset();
  mockPost.mockImplementation((path: string, body: unknown) => real.post(path, body));
});

test("a valid quantity gets the total", async () => {
  await renderWithQuery(<QuoteScreen />);
  await fireEvent.changeText(screen.getByLabelText("Quantity"), "3");
  await fireEvent.press(screen.getByRole("button", { name: "Get quote" }));
  expect(await screen.findByText("Total: 29.97 EUR")).toBeOnTheScreen();
});

test("a coupon takes its discount off", async () => {
  await renderWithQuery(<QuoteScreen />);
  await fireEvent.changeText(screen.getByLabelText("Quantity"), "3");
  await fireEvent.changeText(screen.getByLabelText("Coupon"), "SAVE10");
  await fireEvent.press(screen.getByRole("button", { name: "Get quote" }));
  expect(await screen.findByText("Total: 26.97 EUR")).toBeOnTheScreen();
  expect(screen.getByText("Discount: 3.00 EUR")).toBeOnTheScreen();
});

test("a bad quantity is explained and nothing is sent", async () => {
  await renderWithQuery(<QuoteScreen />);
  await fireEvent.changeText(screen.getByLabelText("Quantity"), "abc");
  await fireEvent.press(screen.getByRole("button", { name: "Get quote" }));
  expect(screen.getByText("Enter a quantity from 1 to 99")).toBeOnTheScreen();
  expect(mockPost).not.toHaveBeenCalled();
});

test("a failed request shows an alert the user can read", async () => {
  mockPost.mockRejectedValue(Object.assign(new Error("the quote service is down"), { name: "ApiError" }));
  await renderWithQuery(<QuoteScreen />);
  await fireEvent.press(screen.getByRole("button", { name: "Get quote" }));
  expect(await screen.findByRole("alert")).toBeOnTheScreen();
});

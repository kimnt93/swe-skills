import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import { onlineManager } from "@tanstack/react-query";

import { createClient } from "../api/client";
import { renderWithQuery } from "../test/render";
import { PricesScreen } from "./PricesScreen";

const mockPush = jest.fn();
jest.mock("expo-router", () => ({ useRouter: () => ({ push: mockPush }) }));

let mockFetch: jest.Mock;
jest.mock("../api", () => ({ api: { get: (path: string) => mockApi().get(path), post: (path: string, body: unknown) => mockApi().post(path, body) } }));
jest.mock("../storage/token", () => ({ readToken: jest.fn(async () => null), saveToken: jest.fn(), clearToken: jest.fn() }));
const mockApi = () => createClient("", mockFetch);

const ok = (data: unknown) =>
  new Response(JSON.stringify({ success: true, status_code: 200, message: "ok", data, error: { code: "", retryable: false } }));
const failure = (status: number, code: string, retryable: boolean) =>
  new Response(JSON.stringify({ success: false, status_code: status, message: "the price service is busy", data: null, error: { code, retryable } }), { status });
const PRODUCTS = [{ id: "p1", name: "Widget", price: "9.99", currency: "EUR" }];

beforeEach(() => {
  mockPush.mockReset();
  mockFetch = jest.fn();
});

test("loading, then the prices", async () => {
  let release: (response: Response) => void = () => {};
  mockFetch.mockImplementation(() => new Promise<Response>((resolve) => { release = resolve; }));
  await renderWithQuery(<PricesScreen />);
  expect(screen.getByLabelText("Loading prices")).toBeOnTheScreen();
  await act(async () => release(ok(PRODUCTS)));
  expect(await screen.findByText("Widget")).toBeOnTheScreen();
  expect(screen.getByText("9.99 EUR")).toBeOnTheScreen();
});

test("a failure worth a retry shows its message and a Try again button that works", async () => {
  mockFetch.mockResolvedValueOnce(failure(503, "unavailable", true)).mockResolvedValueOnce(failure(503, "unavailable", true))
    .mockResolvedValueOnce(failure(503, "unavailable", true)).mockImplementation(async () => ok(PRODUCTS));
  await renderWithQuery(<PricesScreen />);
  expect(await screen.findByText("the price service is busy")).toBeOnTheScreen();
  await fireEvent.press(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Widget")).toBeOnTheScreen();
});

test("an error the user cannot fix by retrying has no Try again button", async () => {
  mockFetch.mockImplementation(async () => failure(403, "forbidden", false));
  await renderWithQuery(<PricesScreen />);
  await screen.findByText("the price service is busy");
  expect(screen.queryByRole("button", { name: "Try again" })).not.toBeOnTheScreen();
});

test("offline, the screen says so instead of an error, and the prices load when the connection is back", async () => {
  mockFetch.mockImplementation(async () => ok(PRODUCTS));
  await act(async () => onlineManager.setOnline(false));
  await renderWithQuery(<PricesScreen />);
  expect(await screen.findByText(/You are offline/)).toBeOnTheScreen();
  await act(async () => onlineManager.setOnline(true));
  expect(await screen.findByText("Widget")).toBeOnTheScreen();
});

test("Get a quote opens the quote screen", async () => {
  mockFetch.mockImplementation(async () => ok(PRODUCTS));
  await renderWithQuery(<PricesScreen />);
  await fireEvent.press(await screen.findByRole("button", { name: "Get a quote" }));
  await waitFor(() => expect(mockPush).toHaveBeenCalledWith("/quote"));
});

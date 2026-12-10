import { fireEvent, render, screen } from "@testing-library/react-native";
import { StyleSheet } from "react-native";

import { Button } from "./Button";
import { MIN_TARGET } from "./theme";

test("a button has the button role and its label as the accessible name", async () => {
  await render(<Button label="Get quote" onPress={() => {}} />);
  expect(screen.getByRole("button", { name: "Get quote" })).toBeOnTheScreen();
});

test("a touch target is at least 44 points (iOS) and 48 dp (Android)", async () => {
  await render(<Button label="Get quote" onPress={() => {}} />);
  const style = StyleSheet.flatten(screen.getByRole("button", { name: "Get quote" }).props.style);
  expect(style.minHeight).toBeGreaterThanOrEqual(44);
  expect(MIN_TARGET).toBeGreaterThanOrEqual(48);
});

test("a busy button does not press twice", async () => {
  const onPress = jest.fn();
  await render(<Button label="Get quote" onPress={onPress} busy />);
  await fireEvent.press(screen.getByRole("button", { name: "Get quote" }));
  expect(onPress).not.toHaveBeenCalled();
});

import { useState } from "react";
import { Platform, StyleSheet, Text } from "react-native";

import { useCreateQuote } from "../api/hooks";
import { Button } from "../ui/Button";
import { describeError } from "../ui/errors";
import { Field } from "../ui/Field";
import { FormScreen } from "../ui/FormScreen";
import { Notice } from "../ui/Notice";
import { colors } from "../ui/theme";

// iOS: the plain number pad has no return key, and on an iPad it floats over the form where the user cannot end the edit
// (and a test finds the button covered); this keyboard has digits and a return key. Android's number pad is fine.
const NUMBER_KEYBOARD = Platform.OS === "ios" ? "numbers-and-punctuation" : "number-pad";
const MESSAGE = "Enter a quantity from 1 to 99";

/** A form: validate before sending, show the server's answer, its error and its busy state. */
export function QuoteScreen() {
  const [quantity, setQuantity] = useState("1");
  const [coupon, setCoupon] = useState("");
  const [invalid, setInvalid] = useState<string | undefined>();
  const quote = useCreateQuote();

  function submit() {
    if (!/^\d{1,2}$/.test(quantity) || Number(quantity) < 1) {
      setInvalid(MESSAGE);
      return;
    }
    setInvalid(undefined);
    quote.mutate({ quantity: Number(quantity), coupon });
  }

  return (
    <FormScreen>
      <Text accessibilityRole="header" style={styles.heading}>Quote</Text>
      <Field label="Quantity" testID="quantity" value={quantity} onChangeText={setQuantity} keyboardType={NUMBER_KEYBOARD} returnKeyType="done" onSubmitEditing={submit} error={invalid} />
      <Field label="Coupon" testID="coupon" value={coupon} onChangeText={setCoupon} autoCapitalize="characters" returnKeyType="done" onSubmitEditing={submit} />
      <Button label="Get quote" onPress={submit} busy={quote.isPending} testID="get-quote" />
      {quote.isError ? <Notice tone="danger" text={describeError(quote.error).text} /> : null}
      {quote.data ? (
        <>
          <Text style={styles.result} testID="total">Total: {quote.data.total} {quote.data.currency}</Text>
          {quote.data.discount !== "0.00" ? <Text style={styles.result} testID="discount">Discount: {quote.data.discount} {quote.data.currency}</Text> : null}
        </>
      ) : null}
    </FormScreen>
  );
}

const styles = StyleSheet.create({
  heading: { fontSize: 28, fontWeight: "700", color: colors.text },
  result: { fontSize: 20, color: colors.text },
});

import css from "./primitives.module.css";

export interface ButtonProps {
  label: string;
  /** onPress, not onClick: the same name as React Native's Pressable. */
  onPress: () => void;
  variant?: "primary" | "secondary" | "ghost";
  disabled?: boolean;
}

export function Button({ label, onPress, variant = "primary", disabled = false }: ButtonProps) {
  return (
    <button type="button" className={css.button} data-variant={variant} disabled={disabled} onClick={onPress}>
      {label}
    </button>
  );
}

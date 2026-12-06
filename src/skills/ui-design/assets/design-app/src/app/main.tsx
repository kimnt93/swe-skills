import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { tokensCss } from "../tokens/css";
import { App } from "./App";
import "./base.css";

const tokens = document.createElement("style");
tokens.textContent = tokensCss();
document.head.prepend(tokens);

const root = document.getElementById("root");
if (!root) {
  throw new Error("index.html has no #root element");
}
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

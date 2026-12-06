import { useSyncExternalStore } from "react";

// The prototype's router: the path and query of the address bar, and navigate(). The developer
// replaces it with the app's own (React Router, the Next.js App Router, React Navigation).

const listeners = new Set<() => void>();

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  window.addEventListener("popstate", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("popstate", listener);
  };
}

function address(): string {
  return `${window.location.pathname}${window.location.search}`;
}

export function useLocation(): { path: string; search: string } {
  const current = useSyncExternalStore(subscribe, address);
  const at = current.indexOf("?");
  if (at === -1) {
    return { path: current, search: "" };
  }
  return { path: current.slice(0, at), search: current.slice(at) };
}

export function navigate(to: string): void {
  window.history.pushState(null, "", to);
  for (const listener of listeners) {
    listener();
  }
}

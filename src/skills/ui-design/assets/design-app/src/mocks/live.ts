import type { OrderEvent, OrdersApi } from "../contract/orders";

// A stand-in for the live stream (a WebSocket or server-sent events) driven by timers: it opens
// after a delay, sends a message every few seconds, can send a message twice (delivery is at least
// once, as after a reconnect), and can drop the connection and reopen it. Unit tests and
// Playwright move its timers with a fake clock.

export interface LiveOptions {
  /** ms between messages */
  everyMs: number;
  /** ms until the stream opens, and reopens after a drop; default 300 */
  connectMs?: number;
  /** send every nth message twice */
  repeatEvery?: number;
  /** drop the connection after this many messages */
  dropAfter?: number;
  /** ms from a drop to the reopen; without it the stream stays down */
  reconnectMs?: number;
  /** stop sending after this many messages */
  limit?: number;
}

export function createLiveFeed(
  next: () => OrderEvent,
  options: LiveOptions,
): OrdersApi["watchOrders"] {
  return (onEvent, onStatus) => {
    const timers = new Set<ReturnType<typeof setTimeout>>();
    let sent = 0;
    let sinceOpen = 0;

    function later(ms: number, run: () => void) {
      const timer = setTimeout(() => {
        timers.delete(timer);
        run();
      }, ms);
      timers.add(timer);
    }

    function send() {
      if (options.limit !== undefined && sent >= options.limit) {
        return;
      }
      if (options.dropAfter !== undefined && sinceOpen >= options.dropAfter) {
        onStatus("reconnecting");
        if (options.reconnectMs !== undefined) {
          later(options.reconnectMs, open);
        }
        return;
      }
      const event = next();
      sent += 1;
      sinceOpen += 1;
      onEvent(event);
      if (options.repeatEvery !== undefined && sent % options.repeatEvery === 0) {
        onEvent(event);
      }
      later(options.everyMs, send);
    }

    function open() {
      sinceOpen = 0;
      onStatus("open");
      later(options.everyMs, send);
    }

    later(options.connectMs ?? 300, open);
    return () => {
      for (const timer of timers) {
        clearTimeout(timer);
      }
      timers.clear();
    };
  };
}

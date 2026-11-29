import { renderHook, act } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useEventStream } from "../api/eventStream";

/** A WebSocket mock whose instances the test drives manually. */
class MockWebSocket {
  static instances: MockWebSocket[] = [];

  onopen: (() => void) | null = null;
  onclose: (() => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  closed = false;

  constructor(public url: string) {
    MockWebSocket.instances.push(this);
  }

  close() {
    this.closed = true;
  }

  // Test drivers: simulate server-side events.
  serverOpen() {
    this.onopen?.();
  }

  serverClose() {
    this.onclose?.();
  }
}

describe("useEventStream reconnect backoff", () => {
  beforeEach(() => {
    MockWebSocket.instances = [];
    vi.useFakeTimers();
    vi.stubGlobal("WebSocket", MockWebSocket);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  const sockets = () => MockWebSocket.instances;
  const socketAt = (index: number): MockWebSocket => {
    const instance = MockWebSocket.instances[index];
    if (!instance) throw new Error(`no socket at index ${index}`);
    return instance;
  };

  it("reconnects after 1s, then 2s, doubling the delay", () => {
    renderHook(() => useEventStream("ws://test/events"));
    expect(sockets()).toHaveLength(1);

    act(() => socketAt(0).serverClose());
    act(() => void vi.advanceTimersByTime(999));
    expect(sockets()).toHaveLength(1);
    act(() => void vi.advanceTimersByTime(1));
    expect(sockets()).toHaveLength(2);

    act(() => socketAt(1).serverClose());
    act(() => void vi.advanceTimersByTime(1999));
    expect(sockets()).toHaveLength(2);
    act(() => void vi.advanceTimersByTime(1));
    expect(sockets()).toHaveLength(3);
  });

  it("caps the backoff at 10 seconds", () => {
    renderHook(() => useEventStream("ws://test/events"));
    // Drive many failed attempts; each reconnect lands at most 10s after the close.
    for (let i = 0; i < 8; i += 1) {
      const before = sockets().length;
      act(() => socketAt(sockets().length - 1).serverClose());
      act(() => void vi.advanceTimersByTime(9999));
      const afterCap = sockets().length;
      act(() => void vi.advanceTimersByTime(1000));
      expect(sockets().length).toBe(before + 1);
      expect(afterCap - before).toBeLessThanOrEqual(1);
    }
  });

  it("resets the backoff after a successful connection", () => {
    renderHook(() => useEventStream("ws://test/events"));
    act(() => socketAt(0).serverClose());
    act(() => void vi.advanceTimersByTime(1000));
    expect(sockets()).toHaveLength(2);

    // A successful open resets the attempt counter: the next close retries after 1s, not 2s.
    act(() => socketAt(1).serverOpen());
    act(() => socketAt(1).serverClose());
    act(() => void vi.advanceTimersByTime(999));
    expect(sockets()).toHaveLength(2);
    act(() => void vi.advanceTimersByTime(1));
    expect(sockets()).toHaveLength(3);
  });

  it("does not reconnect after unmount", () => {
    const { unmount } = renderHook(() => useEventStream("ws://test/events"));
    unmount();
    act(() => socketAt(0).serverClose());
    act(() => void vi.advanceTimersByTime(30000));
    expect(sockets()).toHaveLength(1);
  });
});

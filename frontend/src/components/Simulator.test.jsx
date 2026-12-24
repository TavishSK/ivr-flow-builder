import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi
} from "vitest";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor
} from "@testing-library/react";
import Simulator from "./Simulator";
import { api } from "../api";

vi.mock("../api", () => ({
  api: vi.fn(),
  websocketUrl: (path) => `ws://localhost${path}`
}));

class FakeWebSocket {
  static OPEN = 1;
  static CLOSING = 2;
  static CLOSED = 3;
  static latest = null;

  constructor(url) {
    this.url = url;
    this.readyState = 0;
    this.sent = [];
    FakeWebSocket.latest = this;
  }

  send(value) {
    this.sent.push(JSON.parse(value));
  }

  open() {
    this.readyState = FakeWebSocket.OPEN;
    this.onopen?.();
  }

  emit(message) {
    this.onmessage?.({
      data: JSON.stringify(message)
    });
  }

  close(code = 1000, reason = "") {
    this.readyState = FakeWebSocket.CLOSED;
    this.onclose?.({ code, reason });
  }
}

describe("Live IVR simulator", () => {
  beforeEach(() => {
    FakeWebSocket.latest = null;
    api.mockReset();
    vi.stubGlobal("WebSocket", FakeWebSocket);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("authenticates, sends caller input and displays model decisions", async () => {
    api.mockResolvedValue({
      session_id: "session-test-123",
      websocket_path: "/api/sessions/session-test-123/ws"
    });

    render(
      <Simulator
        token="test-jwt"
        flowId="test_flow"
        versions={[
          {
            version: 1,
            is_published: true
          }
        ]}
        initialVersion={1}
      />
    );

    fireEvent.click(
      screen.getByRole("button", { name: /Start call/i })
    );

    await waitFor(() => {
      expect(FakeWebSocket.latest).not.toBeNull();
    });

    expect(api).toHaveBeenCalledWith("/api/sessions", {
      token: "test-jwt",
      method: "POST",
      body: {
        flow_id: "test_flow",
        version: 1
      }
    });

    const socket = FakeWebSocket.latest;

    expect(socket.url).toBe(
      "ws://localhost/api/sessions/session-test-123/ws"
    );

    act(() => {
      socket.open();
    });

    expect(socket.sent[0]).toEqual({
      type: "auth",
      token: "test-jwt"
    });

    act(() => {
      socket.emit({
        type: "authenticated",
        session_id: "session-test-123"
      });

      socket.emit({
        type: "session_started",
        session_id: "session-test-123",
        flow_id: "test_flow",
        flow_version: 1,
        start_node: "welcome"
      });

      socket.emit({
        type: "input_required",
        session_id: "session-test-123",
        node_id: "collect_reply",
        timeout_seconds: 5,
        attempt: 1,
        max_attempts: 2
      });
    });

    expect(
      await screen.findByText("CALLER RESPONSE REQUIRED")
    ).toBeInTheDocument();

    fireEvent.change(
      screen.getByPlaceholderText("Type the caller's response..."),
      {
        target: {
          value: "Yes, I can pay."
        }
      }
    );

    fireEvent.click(
      screen.getByRole("button", { name: /Send/i })
    );

    expect(socket.sent).toContainEqual({
      type: "input",
      text: "Yes, I can pay."
    });

    act(() => {
      socket.emit({
        type: "runtime_event",
        session_id: "session-test-123",
        event: {
          event_type: "prompt",
          node_id: "welcome",
          data: {
            text: "Welcome to the IVR."
          },
          timestamp: "2026-12-24T12:00:00Z"
        }
      });

      socket.emit({
        type: "runtime_event",
        session_id: "session-test-123",
        event: {
          event_type: "ai_decision",
          node_id: "classify",
          data: {
            intent: "yes",
            confidence: 0.95,
            decision_path: "model",
            use_fallback: false
          },
          timestamp: "2026-12-24T12:00:01Z"
        }
      });

      socket.emit({
        type: "session_completed",
        session_id: "session-test-123",
        status: "ended",
        end_reason: "accepted",
        steps_executed: 4
      });
    });

    expect(
      await screen.findByText("Session ended · accepted")
    ).toBeInTheDocument();

    expect(
      screen.getByText(/AI decision: yes \(0.95\) · model/)
    ).toBeInTheDocument();

    expect(
      screen.getByText("ended", { selector: ".status-pill" })
    ).toBeInTheDocument();
  });
});

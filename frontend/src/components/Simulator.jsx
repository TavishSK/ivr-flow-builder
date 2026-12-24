import { useEffect, useRef, useState } from "react";
import {
  Activity,
  ArrowRight,
  CircleStop,
  Play,
  Send,
  Wifi
} from "lucide-react";
import { api, websocketUrl } from "../api";

function readableEvent(event) {
  const data = event?.data || {};

  if (event?.event_type === "prompt") {
    return data.text || "Prompt played";
  }

  if (event?.event_type === "caller_input") {
    return `Caller input: ${data.text || data.input || ""}`;
  }

  if (event?.event_type === "ai_decision") {
    const path = data.decision_path || "unknown path";
    const fallback = data.use_fallback ? " · fallback used" : "";
    const reason = data.fallback_reason
      ? ` · ${data.fallback_reason}`
      : "";

    return (
      `AI decision: ${data.intent || "unknown"} ` +
      `(${data.confidence ?? "n/a"}) · ${path}${fallback}${reason}`
    );
  }

  return event?.event_type || "Runtime event";
}

export default function Simulator({
  token,
  flowId,
  versions,
  initialVersion
}) {
  const [version, setVersion] = useState(
    String(initialVersion || versions?.[0]?.version || 1)
  );
  const [status, setStatus] = useState("idle");
  const [sessionId, setSessionId] = useState("");
  const [pendingInput, setPendingInput] = useState(null);
  const [callerText, setCallerText] = useState("");
  const [events, setEvents] = useState([]);
  const [error, setError] = useState("");
  const socketRef = useRef(null);
  const completedRef = useRef(false);

  useEffect(() => {
    return () => {
      const socket = socketRef.current;
      if (socket && socket.readyState < WebSocket.CLOSING) {
        socket.close();
      }
    };
  }, []);

  const appendEvent = (kind, message, detail = null) => {
    setEvents((current) => [
      ...current,
      {
        id: `${Date.now()}-${Math.random()}`,
        kind,
        message,
        detail,
        time: new Date().toLocaleTimeString()
      }
    ]);
  };

  const startSimulation = async () => {
    setError("");
    setEvents([]);
    setPendingInput(null);
    setSessionId("");
    completedRef.current = false;
    setStatus("creating");

    try {
      const created = await api("/api/sessions", {
        token,
        method: "POST",
        body: {
          flow_id: flowId,
          version: Number(version)
        }
      });

      setSessionId(created.session_id);
      appendEvent(
        "system",
        `Session created · version ${created.flow_version}`
      );
      setStatus("connecting");

      const socket = new WebSocket(
        websocketUrl(created.websocket_path)
      );
      socketRef.current = socket;

      socket.onopen = () => {
        socket.send(
          JSON.stringify({
            type: "auth",
            token
          })
        );
      };

      socket.onmessage = (messageEvent) => {
        let message;

        try {
          message = JSON.parse(messageEvent.data);
        } catch {
          appendEvent("error", "Received an invalid WebSocket message.");
          return;
        }

        if (message.type === "authenticated") {
          setStatus("running");
          appendEvent("system", "WebSocket authenticated.");
        } else if (message.type === "session_started") {
          appendEvent(
            "system",
            `Call started · flow ${message.flow_id} · start node ${message.start_node}`
          );
        } else if (message.type === "runtime_event") {
          const event = message.event;
          appendEvent(
            "runtime",
            readableEvent(event),
            `${event.node_id || "node"} · ${event.event_type}`
          );
        } else if (message.type === "input_required") {
          setPendingInput(message);
          setCallerText("");
          appendEvent(
            "input",
            `Waiting for caller input at ${message.node_id}`,
            `Attempt ${message.attempt} of ${message.max_attempts}`
          );
        } else if (message.type === "session_completed") {
          completedRef.current = true;
          setPendingInput(null);
          setStatus(message.status || "ended");
          appendEvent(
            "success",
            `Session ${message.status} · ${message.end_reason || "completed"}`,
            `${message.steps_executed ?? "?"} steps executed`
          );
        } else if (
          message.type === "error" ||
          message.type === "runtime_error" ||
          message.type === "protocol_error"
        ) {
          setError(message.message || message.code || "Simulator error.");
          appendEvent(
            "error",
            message.message || message.code || "Simulator error."
          );
        } else {
          appendEvent("system", message.type || "WebSocket message");
        }
      };

      socket.onerror = () => {
        setError("WebSocket connection failed. Check that the API is running.");
        setStatus("error");
      };

      socket.onclose = (event) => {
        if (!completedRef.current) {
          setStatus((current) =>
            current === "error" ? current : "disconnected"
          );

          if (event.code !== 1000) {
            appendEvent(
              "warning",
              `WebSocket closed (${event.code}).`
            );
          }
        }
      };
    } catch (caught) {
      setStatus("error");
      setError(caught.message);
      appendEvent("error", caught.message);
    }
  };

  const sendInput = (event) => {
    event.preventDefault();

    const socket = socketRef.current;
    const text = callerText.trim();

    if (!text || !pendingInput) return;

    if (!socket || socket.readyState !== WebSocket.OPEN) {
      setError("The simulator WebSocket is not connected.");
      return;
    }

    socket.send(JSON.stringify({ type: "input", text }));
    appendEvent("caller", text, `Sent to ${pendingInput.node_id}`);
    setPendingInput(null);
    setCallerText("");
  };

  const stopSimulation = () => {
    const socket = socketRef.current;

    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ type: "disconnect" }));
      socket.close(1000, "Stopped by simulator user");
    }

    setPendingInput(null);
    setStatus("disconnected");
    appendEvent("warning", "Simulation stopped by user.");
  };

  const active =
    ["creating", "connecting", "running"].includes(status);

  return (
    <div className="simulator-layout">
      <section className="simulator-main">
        <div className="section-heading">
          <div>
            <span className="eyebrow">LIVE SESSION</span>
            <h2>Call simulator</h2>
            <p>Execute the saved flow through the real backend runtime.</p>
          </div>
          <span className={`status-pill ${status}`}>
            <span className="status-dot" />
            {status}
          </span>
        </div>

        <div className="simulator-controls">
          <label className="field inline-field">
            <span>Flow version</span>
            <select
              value={version}
              onChange={(event) => setVersion(event.target.value)}
              disabled={active}
            >
              {(versions || []).map((item) => (
                <option key={item.version} value={item.version}>
                  v{item.version} {item.is_published ? "· published" : ""}
                </option>
              ))}
              {(!versions || versions.length === 0) && (
                <option value={initialVersion || 1}>
                  v{initialVersion || 1}
                </option>
              )}
            </select>
          </label>

          {!active ? (
            <button
              className="button primary"
              onClick={startSimulation}
              type="button"
              disabled={!flowId}
            >
              <Play size={16} />
              Start call
            </button>
          ) : (
            <button
              className="button danger-button"
              onClick={stopSimulation}
              type="button"
            >
              <CircleStop size={16} />
              Stop call
            </button>
          )}
        </div>

        <div className="session-meta">
          <div>
            <span>FLOW ID</span>
            <code>{flowId}</code>
          </div>
          <div>
            <span>SESSION ID</span>
            <code>{sessionId || "Not started"}</code>
          </div>
        </div>

        {error && (
          <div className="error-banner">
            <span>{error}</span>
          </div>
        )}

        <div className="event-console">
          <div className="console-heading">
            <div>
              <Activity size={16} />
              <strong>Execution trace</strong>
            </div>
            <span>{events.length} events</span>
          </div>

          <div className="event-list">
            {events.length === 0 ? (
              <div className="console-empty">
                <Wifi size={26} />
                <strong>Simulator ready</strong>
                <p>Start a call to view live runtime events here.</p>
              </div>
            ) : (
              events.map((event) => (
                <div
                  className={`event-row ${event.kind}`}
                  key={event.id}
                >
                  <span className="event-time">{event.time}</span>
                  <div className="event-copy">
                    <strong>{event.message}</strong>
                    {event.detail && <small>{event.detail}</small>}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {pendingInput && (
          <form className="caller-input-panel" onSubmit={sendInput}>
            <div>
              <span className="eyebrow">CALLER RESPONSE REQUIRED</span>
              <strong>{pendingInput.node_id}</strong>
              <small>
                Attempt {pendingInput.attempt} of {pendingInput.max_attempts}
                {" · "}Timeout {pendingInput.timeout_seconds}s
              </small>
            </div>

            <div className="caller-input-row">
              <input
                autoFocus
                value={callerText}
                onChange={(event) => setCallerText(event.target.value)}
                placeholder="Type the caller's response..."
                maxLength={4096}
              />
              <button
                className="button primary"
                type="submit"
                disabled={!callerText.trim()}
              >
                <Send size={15} />
                Send
              </button>
            </div>
          </form>
        )}

        {status === "running" && !pendingInput && (
          <div className="waiting-strip">
            <span className="pulse-dot" />
            Runtime active. Waiting for the next event or caller input.
          </div>
        )}

        <div className="simulator-footnote">
          <ArrowRight size={14} />
          This is a text-based IVR simulation. Runtime execution, AI
          classification, retries and persistence happen on the backend.
        </div>
      </section>
    </div>
  );
}

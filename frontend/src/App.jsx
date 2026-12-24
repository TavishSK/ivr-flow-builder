import { lazy, Suspense, useEffect, useRef, useState } from "react";
import {
  Activity,
  ArrowUpRight,
  BarChart3,
  Blocks,
  Bot,
  Check,
  ChevronDown,
  CirclePlus,
  CloudUpload,
  Code2,
  FileJson,
  GitBranch,
  Layers3,
  LogOut,
  Plus,
  RadioTower,
  Save,
  ShieldCheck,
  Sparkles,
  Workflow
} from "lucide-react";
import { api } from "./api";
import { createDefaultFlow } from "./flow";
const FlowEditor = lazy(() => import("./components/FlowEditor"));
const Simulator = lazy(() => import("./components/Simulator"));

function LoginScreen({ onLogin }) {
  const [email, setEmail] = useState("demo@ivr.local");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");

    try {
      const result = await api("/api/auth/login", {
        method: "POST",
        body: { email, password }
      });
      onLogin(result.access_token);
    } catch (caught) {
      setError(caught.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="login-screen">
      <div className="login-decoration decoration-one" />
      <div className="login-decoration decoration-two" />

      <section className="login-card">
        <div className="brand-lockup">
          <div className="brand-mark">
            <Workflow size={25} />
          </div>
          <div>
            <strong>IVR Studio</strong>
            <span>FLOW BUILDER & SIMULATOR</span>
          </div>
        </div>

        <div className="login-copy">
          <span className="eyebrow">PROJECT F</span>
          <h1>Build smarter conversations.</h1>
          <p>
            Design, validate and simulate AI-assisted interactive voice
            response flows.
          </p>
        </div>

        <form onSubmit={submit} className="login-form">
          <label className="field">
            <span>Email address</span>
            <input
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              autoComplete="username"
              required
            />
          </label>

          <label className="field">
            <span>Password</span>
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              required
            />
          </label>

          {error && <div className="error-banner">{error}</div>}

          <button
            className="button primary login-submit"
            type="submit"
            disabled={busy}
          >
            {busy ? "Signing in..." : "Sign in"}
            <ArrowUpRight size={17} />
          </button>
        </form>

        <div className="login-security">
          <ShieldCheck size={15} />
          <span>Protected by backend JWT authentication</span>
        </div>
      </section>

      <p className="login-caption">
        LOCAL-FIRST · FASTAPI · OLLAMA · WEBSOCKET
      </p>
    </main>
  );
}

function NewFlowDialog({ onClose, onCreate, busy, error }) {
  const [name, setName] = useState("New IVR flow");
  const [flowId, setFlowId] = useState("new_ivr_flow");
  const [description, setDescription] = useState("");

  const updateName = (value) => {
    setName(value);
    setFlowId(
      value
        .toLowerCase()
        .trim()
        .replace(/[^a-z0-9]+/g, "_")
        .replace(/^_+|_+$/g, "")
        .slice(0, 128)
    );
  };

  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <section
        className="modal-card"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <div className="modal-heading">
          <div>
            <span className="eyebrow">CREATE PROJECT</span>
            <h2>New IVR flow</h2>
          </div>
          <button className="icon-button" onClick={onClose} type="button">
            ×
          </button>
        </div>

        <form
          onSubmit={(event) => {
            event.preventDefault();
            onCreate({ name, flowId, description });
          }}
        >
          <label className="field">
            <span>Flow name</span>
            <input
              value={name}
              onChange={(event) => updateName(event.target.value)}
              required
              maxLength={255}
            />
          </label>

          <label className="field">
            <span>Flow ID</span>
            <input
              value={flowId}
              onChange={(event) =>
                setFlowId(
                  event.target.value
                    .toLowerCase()
                    .replace(/[^a-z0-9_-]/g, "_")
                    .slice(0, 128)
                )
              }
              required
              maxLength={128}
            />
          </label>

          <label className="field">
            <span>Description (optional)</span>
            <textarea
              rows={3}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              maxLength={2000}
            />
          </label>

          {error && <div className="error-banner">{error}</div>}

          <div className="modal-actions">
            <button
              className="button secondary"
              onClick={onClose}
              type="button"
            >
              Cancel
            </button>
            <button
              className="button primary"
              type="submit"
              disabled={busy || !name.trim() || !flowId.trim()}
            >
              {busy ? "Creating..." : "Create flow"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

function Dashboard({ flows, onOpen, onNew, onImport }) {
  return (
    <div className="page-content">
      <section className="welcome-panel">
        <div>
          <span className="eyebrow">WORKSPACE OVERVIEW</span>
          <h1>Design your next conversation.</h1>
          <p>
            Build visual IVR journeys, test runtime decisions and track
            session outcomes from one workspace.
          </p>
          <button className="button primary" onClick={onNew} type="button">
            <Plus size={16} />
            Create a flow
          </button>
        </div>
        <div className="welcome-graphic">
          <div className="graphic-node graphic-node-one">
            <RadioTower size={20} />
          </div>
          <div className="graphic-line graphic-line-one" />
          <div className="graphic-node graphic-node-two">
            <Bot size={20} />
          </div>
          <div className="graphic-line graphic-line-two" />
          <div className="graphic-node graphic-node-three">
            <GitBranch size={20} />
          </div>
        </div>
      </section>

      <div className="section-heading flows-heading">
        <div>
          <span className="eyebrow">YOUR WORKSPACE</span>
          <h2>IVR flows <span className="count-badge">{flows.length}</span></h2>
        </div>
        <div className="heading-actions">
          <button className="button secondary" onClick={onImport} type="button">
            <CloudUpload size={15} />
            Import JSON
          </button>
          <button className="button primary" onClick={onNew} type="button">
            <Plus size={15} />
            New flow
          </button>
        </div>
      </div>

      {flows.length === 0 ? (
        <div className="empty-state">
          <div className="empty-icon"><Workflow size={25} /></div>
          <h3>No flows yet</h3>
          <p>Create your first flow or import an existing flow JSON file.</p>
          <button className="button primary" onClick={onNew} type="button">
            <CirclePlus size={16} />
            Create your first flow
          </button>
        </div>
      ) : (
        <div className="flow-card-grid">
          {flows.map((flow) => (
            <button
              className="flow-card"
              key={flow.flow_id}
              onClick={() => onOpen(flow.flow_id)}
              type="button"
            >
              <div className="flow-card-top">
                <div className="flow-card-icon">
                  <Workflow size={19} />
                </div>
                <span className="flow-card-open">
                  <ArrowUpRight size={16} />
                </span>
              </div>
              <h3>{flow.name}</h3>
              <p>{flow.description || "No description provided."}</p>
              <div className="flow-card-footer">
                <code>{flow.flow_id}</code>
                <span>Open editor</span>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function AnalyticsView({ token, flows, selectedFlow, onSelectFlow }) {
  const [flowId, setFlowId] = useState(selectedFlow || flows[0]?.flow_id || "");
  const [analytics, setAnalytics] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const selectedIsAvailable = flows.some(
      (flow) => flow.flow_id === selectedFlow
    );
    const currentIsAvailable = flows.some(
      (flow) => flow.flow_id === flowId
    );
    const nextFlowId = selectedIsAvailable
      ? selectedFlow
      : currentIsAvailable
        ? flowId
        : flows[0]?.flow_id || "";

    if (nextFlowId !== flowId) {
      setFlowId(nextFlowId);
    }
  }, [flows, flowId, selectedFlow]);

  useEffect(() => {
    if (!flowId) {
      setAnalytics(null);
      return;
    }

    let cancelled = false;
    setBusy(true);
    setError("");

    api(`/api/flows/${encodeURIComponent(flowId)}/analytics`, { token })
      .then((result) => {
        if (!cancelled) setAnalytics(result);
      })
      .catch((caught) => {
        if (!cancelled) setError(caught.message);
      })
      .finally(() => {
        if (!cancelled) setBusy(false);
      });

    return () => {
      cancelled = true;
    };
  }, [flowId, token]);

  const sessions = analytics?.sessions || {};
  const events = analytics?.events || {};
  const ai = analytics?.ai || {};

  const totalSessions = sessions.total ?? 0;
  const endedSessions = sessions.by_status?.ended ?? 0;
  const completionRate =
    sessions.completion_rate_percent ??
    (totalSessions ? (endedSessions / totalSessions) * 100 : 0);

  const cards = [
    {
      label: "Total sessions",
      value: totalSessions,
      detail: `${endedSessions} ended`,
      icon: Activity
    },
    {
      label: "Completion rate",
      value: `${Number(completionRate).toFixed(1)}%`,
      detail: "Ended / total sessions",
      icon: Check
    },
    {
      label: "Runtime events",
      value: events.total ?? 0,
      detail: "Persisted execution events",
      icon: Layers3
    },
    {
      label: "AI decisions",
      value: ai.decision_count ?? 0,
      detail: `${ai.model_result_count ?? 0} model results`,
      icon: Bot
    },
    {
      label: "Average confidence",
      value:
        ai.average_confidence == null
          ? "—"
          : `${(Number(ai.average_confidence) * 100).toFixed(1)}%`,
      detail: "Across AI decisions",
      icon: Sparkles
    },
    {
      label: "Fallback rate",
      value:
        ai.fallback_rate_percent == null
          ? "—"
          : `${Number(ai.fallback_rate_percent).toFixed(1)}%`,
      detail: `${ai.fallback_count ?? 0} true fallback(s)`,
      icon: BarChart3
    }
  ];

  return (
    <div className="page-content">
      <div className="section-heading">
        <div>
          <span className="eyebrow">OBSERVABILITY</span>
          <h1>Flow analytics</h1>
          <p>Session outcomes, runtime activity and AI decision quality.</p>
        </div>
        <label className="field analytics-flow-select">
          <span>Select flow</span>
          <select
            value={flowId}
            onChange={(event) => {
              const nextFlowId = event.target.value;
              setFlowId(nextFlowId);
              onSelectFlow?.(nextFlowId);
            }}
            disabled={!flows.length}
          >
            {flows.map((flow) => (
              <option key={flow.flow_id} value={flow.flow_id}>
                {flow.name}
              </option>
            ))}
          </select>
        </label>
      </div>

      {error && <div className="error-banner">{error}</div>}

      {busy ? (
        <div className="loading-state">Loading analytics...</div>
      ) : !flowId ? (
        <div className="empty-state">
          <BarChart3 size={28} />
          <h3>No flow selected</h3>
          <p>Create a flow before viewing its analytics.</p>
        </div>
      ) : analytics ? (
        <>
          <div className="analytics-grid">
            {cards.map((card) => {
              const Icon = card.icon;
              return (
                <article className="metric-card" key={card.label}>
                  <div className="metric-icon"><Icon size={18} /></div>
                  <span>{card.label}</span>
                  <strong>{card.value}</strong>
                  <small>{card.detail}</small>
                </article>
              );
            })}
          </div>

          <div className="analytics-detail-grid">
            <section className="surface-card">
              <div className="card-heading">
                <div>
                  <span className="eyebrow">SESSION BREAKDOWN</span>
                  <h3>By status</h3>
                </div>
              </div>
              {Object.entries(sessions.by_status || {}).length ? (
                Object.entries(sessions.by_status).map(([name, value]) => (
                  <div className="bar-row" key={name}>
                    <span>{name.replaceAll("_", " ")}</span>
                    <div className="bar-track">
                      <div
                        className="bar-fill"
                        style={{
                          width: `${
                            totalSessions
                              ? (Number(value) / totalSessions) * 100
                              : 0
                          }%`
                        }}
                      />
                    </div>
                    <strong>{value}</strong>
                  </div>
                ))
              ) : (
                <p className="muted-copy">No session data yet.</p>
              )}
            </section>

            <section className="surface-card">
              <div className="card-heading">
                <div>
                  <span className="eyebrow">AI CLASSIFICATION</span>
                  <h3>Decision paths</h3>
                </div>
              </div>
              {Object.entries(ai.decision_path_counts || {}).length ? (
                Object.entries(ai.decision_path_counts).map(([name, value]) => (
                  <div className="simple-stat" key={name}>
                    <span>{name.replaceAll("_", " ")}</span>
                    <strong>{value}</strong>
                  </div>
                ))
              ) : (
                <p className="muted-copy">No AI decisions yet.</p>
              )}

              <div className="subsection-heading">Intent counts</div>
              {Object.entries(ai.intent_counts || {}).length ? (
                Object.entries(ai.intent_counts).map(([name, value]) => (
                  <div className="simple-stat" key={name}>
                    <span>{name}</span>
                    <strong>{value}</strong>
                  </div>
                ))
              ) : (
                <p className="muted-copy">No classified intents yet.</p>
              )}

              <div className="subsection-heading">Model reliability</div>
              <div className="simple-stat">
                <span>Model attempts</span>
                <strong>{ai.model_attempts ?? 0}</strong>
              </div>
              <div className="simple-stat">
                <span>Model failures</span>
                <strong>{ai.model_failures ?? 0}</strong>
              </div>
              <div className="simple-stat">
                <span>Invalid responses</span>
                <strong>{ai.invalid_model_responses ?? 0}</strong>
              </div>
              <div className="simple-stat">
                <span>Model latency p50</span>
                <strong>
                  {ai.model_latency_ms?.p50 == null
                    ? "—"
                    : `${ai.model_latency_ms.p50} ms`}
                </strong>
              </div>
              {Object.entries(ai.fallback_reason_counts || {}).map(
                ([reason, count]) => (
                  <div className="simple-stat" key={reason}>
                    <span>{reason.replaceAll("_", " ")}</span>
                    <strong>{count}</strong>
                  </div>
                )
              )}
            </section>
          </div>
        </>
      ) : (
        <div className="loading-state">No analytics available.</div>
      )}
    </div>
  );
}

export default function App() {
  const [token, setToken] = useState(
    () => sessionStorage.getItem("ivr_access_token") || ""
  );
  const [user, setUser] = useState(null);
  const [flows, setFlows] = useState([]);
  const [page, setPage] = useState("dashboard");
  const [selectedFlow, setSelectedFlow] = useState(
    () => sessionStorage.getItem("ivr_selected_flow") || ""
  );
  const [flowDetail, setFlowDetail] = useState(null);
  const [versions, setVersions] = useState([]);
  const [currentVersion, setCurrentVersion] = useState(1);
  const [draft, setDraft] = useState(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [newDialog, setNewDialog] = useState(false);
  const [createError, setCreateError] = useState("");
  const [creating, setCreating] = useState(false);
  const importRef = useRef(null);

  const clearAuthentication = () => {
    sessionStorage.removeItem("ivr_access_token");
    sessionStorage.removeItem("ivr_selected_flow");
    setToken("");
    setUser(null);
    setFlows([]);
    setSelectedFlow("");
    setDraft(null);
    setFlowDetail(null);
    setVersions([]);
  };

  const refreshFlows = async (activeToken = token) => {
    const result = await api("/api/flows?limit=100&offset=0", {
      token: activeToken
    });
    setFlows(result.items || []);
    return result.items || [];
  };

  useEffect(() => {
    if (!token) return undefined;

    let cancelled = false;

    const bootstrap = async () => {
      try {
        const currentUser = await api("/api/auth/me", { token });
        const list = await api("/api/flows?limit=100&offset=0", { token });
        const listItems = list.items || [];
        const savedFlowId = sessionStorage.getItem("ivr_selected_flow") || "";
        let restoredFlow = null;
        let restoredVersions = [];

        if (savedFlowId && listItems.some((flow) => flow.flow_id === savedFlowId)) {
          try {
            const [detail, versionResult] = await Promise.all([
              api(`/api/flows/${encodeURIComponent(savedFlowId)}`, { token }),
              api(`/api/flows/${encodeURIComponent(savedFlowId)}/versions`, { token })
            ]);
            restoredFlow = detail;
            restoredVersions = versionResult.items || [];
          } catch {
            sessionStorage.removeItem("ivr_selected_flow");
          }
        } else if (savedFlowId) {
          sessionStorage.removeItem("ivr_selected_flow");
        }

        if (!cancelled) {
          setUser(currentUser);
          setFlows(listItems);

          if (restoredFlow?.latest_version?.flow) {
            const latest = restoredFlow.latest_version;
            setSelectedFlow(savedFlowId);
            setFlowDetail(restoredFlow);
            setVersions(restoredVersions);
            setCurrentVersion(latest.version);
            setDraft({
              start: latest.flow.start,
              nodes: latest.flow.nodes
            });
          } else {
            setSelectedFlow("");
          }
        }
      } catch {
        if (!cancelled) clearAuthentication();
      }
    };

    bootstrap();

    return () => {
      cancelled = true;
    };
  }, [token]);

  const handleLogin = (accessToken) => {
    sessionStorage.setItem("ivr_access_token", accessToken);
    setToken(accessToken);
  };

  const loadFlow = async (flowId, destination = "builder") => {
    setLoading(true);
    setError("");

    try {
      const [detail, versionResult] = await Promise.all([
        api(`/api/flows/${encodeURIComponent(flowId)}`, { token }),
        api(`/api/flows/${encodeURIComponent(flowId)}/versions`, { token })
      ]);

      const latest = detail.latest_version;
      const availableVersions = versionResult.items || [];

      setSelectedFlow(flowId);
      sessionStorage.setItem("ivr_selected_flow", flowId);
      setFlowDetail(detail);
      setVersions(availableVersions);

      if (latest?.flow) {
        setCurrentVersion(latest.version);
        setDraft({
          start: latest.flow.start,
          nodes: latest.flow.nodes
        });
      } else {
        setDraft(null);
      }

      setPage(destination);
    } catch (caught) {
      setError(caught.message);
    } finally {
      setLoading(false);
    }
  };

  const selectVersion = async (versionNumber) => {
    if (!selectedFlow) return;

    setLoading(true);
    setError("");

    try {
      const result = await api(
        `/api/flows/${encodeURIComponent(selectedFlow)}/versions/${versionNumber}`,
        { token }
      );

      setCurrentVersion(result.version);
      setDraft({
        start: result.flow.start,
        nodes: result.flow.nodes
      });
    } catch (caught) {
      setError(caught.message);
    } finally {
      setLoading(false);
    }
  };

  const handleCreateFlow = async ({ name, flowId, description }) => {
    setCreating(true);
    setCreateError("");

    try {
      const content = createDefaultFlow();

      await api("/api/flows", {
        token,
        method: "POST",
        body: {
          flow_id: flowId,
          name,
          description: description || null,
          ...content
        }
      });

      await refreshFlows();
      setNewDialog(false);
      setNotice("Flow created with version 1.");
      await loadFlow(flowId);
    } catch (caught) {
      setCreateError(caught.message);
    } finally {
      setCreating(false);
    }
  };

  const saveVersion = async () => {
    if (!selectedFlow || !draft) return;

    setSaving(true);
    setError("");

    try {
      const result = await api(
        `/api/flows/${encodeURIComponent(selectedFlow)}/versions`,
        {
          token,
          method: "POST",
          body: draft
        }
      );

      await refreshFlows();
      await loadFlow(selectedFlow);
      setCurrentVersion(result.version);
      setNotice(`Version ${result.version} saved and validated.`);
    } catch (caught) {
      setError(caught.message);
    } finally {
      setSaving(false);
    }
  };

  const publishVersion = async () => {
    if (!selectedFlow || !currentVersion) return;

    setPublishing(true);
    setError("");

    try {
      await api(
        `/api/flows/${encodeURIComponent(selectedFlow)}/versions/${currentVersion}/publish`,
        { token, method: "POST" }
      );

      await loadFlow(selectedFlow);
      setNotice(`Version ${currentVersion} published.`);
    } catch (caught) {
      setError(caught.message);
    } finally {
      setPublishing(false);
    }
  };

  const importFlow = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;

    setError("");

    try {
      const parsed = JSON.parse(await file.text());
      const flowId = String(
        parsed.flow_id ||
        file.name.replace(/\.json$/i, "").toLowerCase().replace(/[^a-z0-9_-]+/g, "_")
      ).slice(0, 128);

      if (!parsed.start || !parsed.nodes) {
        throw new Error("The JSON must contain a start node and a nodes object.");
      }

      await api("/api/flows", {
        token,
        method: "POST",
        body: {
          flow_id: flowId,
          name: file.name.replace(/\.json$/i, ""),
          description: "Imported from JSON",
          start: parsed.start,
          nodes: parsed.nodes
        }
      });

      await refreshFlows();
      setNotice("Flow imported and validated successfully.");
      await loadFlow(flowId);
    } catch (caught) {
      setError(caught.message);
    } finally {
      event.target.value = "";
    }
  };

  const publishedVersion = flowDetail?.published_version;

  if (!token || !user) {
    return <LoginScreen onLogin={handleLogin} />;
  }

  const navigate = (destination) => {
    if (destination === "builder" || destination === "simulator") {
      const flowId = selectedFlow || flows[0]?.flow_id;
      if (!flowId) return;

      if (flowDetail?.flow_id === flowId && draft) {
        setPage(destination);
      } else {
        void loadFlow(flowId, destination);
      }
      return;
    }

    setPage(destination);
  };

  const navItems = [
    { id: "dashboard", label: "Workspace", icon: Blocks },
    { id: "builder", label: "Flow builder", icon: Workflow, disabled: flows.length === 0 },
    { id: "simulator", label: "Simulator", icon: RadioTower, disabled: flows.length === 0 },
    { id: "analytics", label: "Analytics", icon: BarChart3 }
  ];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-mark"><Workflow size={22} /></div>
          <div>
            <strong>IVR Studio</strong>
            <span>PROJECT F</span>
          </div>
        </div>

        <div className="workspace-label">WORKSPACE</div>
        <nav className="sidebar-nav">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                className={`nav-item ${page === item.id ? "active" : ""}`}
                onClick={() => navigate(item.id)}
                disabled={item.disabled}
                type="button"
              >
                <Icon size={17} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="sidebar-bottom">
          <div className="backend-status">
            <span className="online-dot" />
            <div>
              <strong>Backend connected</strong>
              <small>127.0.0.1:8000</small>
            </div>
          </div>
          <div className="user-profile">
            <div className="avatar">{user.email?.slice(0, 1).toUpperCase()}</div>
            <div className="user-copy">
              <strong>{user.email}</strong>
              <small>Authenticated user</small>
            </div>
            <button
              className="icon-button"
              onClick={clearAuthentication}
              title="Sign out"
              type="button"
            >
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb">
            <span>IVR Studio</span>
            <span className="breadcrumb-separator">/</span>
            <strong>
              {page === "dashboard"
                ? "Workspace"
                : page === "builder"
                  ? "Flow builder"
                  : page === "simulator"
                    ? "Simulator"
                    : "Analytics"}
            </strong>
            {selectedFlow && page !== "dashboard" && (
              <>
                <span className="breadcrumb-separator">/</span>
                <span>{selectedFlow}</span>
              </>
            )}
          </div>

          {page === "builder" && selectedFlow && (
            <div className="topbar-actions">
              <label className="version-picker">
                <Layers3 size={15} />
                <span>Version</span>
                <select
                  value={currentVersion}
                  onChange={(event) =>
                    selectVersion(Number(event.target.value))
                  }
                  disabled={loading}
                >
                  {versions.map((version) => (
                    <option key={version.version} value={version.version}>
                      v{version.version}
                      {version.is_published ? " · Published" : ""}
                    </option>
                  ))}
                </select>
                <ChevronDown size={13} />
              </label>

              <button
                className="button secondary small"
                onClick={publishVersion}
                disabled={publishing || !currentVersion}
                type="button"
              >
                <Check size={14} />
                {publishing ? "Publishing..." : "Publish"}
              </button>

              <button
                className="button primary small"
                onClick={saveVersion}
                disabled={saving || loading || !draft}
                type="button"
              >
                <Save size={14} />
                {saving ? "Saving..." : "Save version"}
              </button>
            </div>
          )}

          {page === "dashboard" && (
            <button
              className="button primary small"
              onClick={() => setNewDialog(true)}
              type="button"
            >
              <Plus size={15} />
              New flow
            </button>
          )}
        </header>

        {(error || notice) && (
          <div className={`app-notice ${error ? "error" : "success"}`}>
            <span>{error || notice}</span>
            <button
              onClick={() => {
                setError("");
                setNotice("");
              }}
              type="button"
            >
              ×
            </button>
          </div>
        )}

        {loading && page === "builder" ? (
          <div className="loading-state">Loading flow...</div>
        ) : page === "dashboard" ? (
          <Dashboard
            flows={flows}
            onOpen={loadFlow}
            onNew={() => setNewDialog(true)}
            onImport={() => importRef.current?.click()}
          />
        ) : page === "builder" ? (
          selectedFlow && draft ? (
            <div className="builder-page">
              <div className="builder-titlebar">
                <div>
                  <span className="eyebrow">VISUAL WORKFLOW EDITOR</span>
                  <h1>{flowDetail?.name || selectedFlow}</h1>
                  <p>
                    {flowDetail?.description ||
                      "Connect nodes to define the caller journey."}
                  </p>
                </div>
                <div className="builder-badges">
                  <span className="neutral-badge">v{currentVersion}</span>
                  {publishedVersion === currentVersion && (
                    <span className="published-badge">
                      <Check size={12} /> Published
                    </span>
                  )}
                </div>
              </div>

              <Suspense
                fallback={
                  <div className="loading-state">
                    Loading visual flow editor...
                  </div>
                }
              >
                <FlowEditor
                  key={`${selectedFlow}-${currentVersion}`}
                  flow={draft}
                  onChange={setDraft}
                  validationMessage=""
                />
              </Suspense>
            </div>
          ) : (
            <div className="empty-state">
              <Workflow size={28} />
              <h3>Select a flow to begin</h3>
              <p>Open a flow from your workspace.</p>
              <button
                className="button primary"
                onClick={() => setPage("dashboard")}
                type="button"
              >
                Go to workspace
              </button>
            </div>
          )
        ) : page === "simulator" ? (
          selectedFlow ? (
            <div className="page-content">
              <div className="builder-titlebar simulator-titlebar">
                <div>
                  <span className="eyebrow">TEST YOUR FLOW</span>
                  <h1>{flowDetail?.name || selectedFlow}</h1>
                  <p>Execute the selected saved version in a live session.</p>
                </div>
              </div>
              <Suspense
                fallback={
                  <div className="loading-state">
                    Loading call simulator...
                  </div>
                }
              >
                <Simulator
                  key={`${selectedFlow}-${currentVersion}`}
                  token={token}
                  flowId={selectedFlow}
                  versions={versions}
                  initialVersion={publishedVersion || currentVersion}
                />
              </Suspense>
            </div>
          ) : (
            <div className="empty-state">
              <RadioTower size={28} />
              <h3>Select a flow first</h3>
              <p>The simulator runs a saved flow version.</p>
              <button
                className="button primary"
                onClick={() => setPage("dashboard")}
                type="button"
              >
                Choose a flow
              </button>
            </div>
          )
        ) : (
          <AnalyticsView
            token={token}
            flows={flows}
            selectedFlow={selectedFlow}
            onSelectFlow={(flowId) => loadFlow(flowId, "analytics")}
          />
        )}
      </main>

      <input
        ref={importRef}
        type="file"
        accept=".json,application/json"
        hidden
        onChange={importFlow}
      />

      {newDialog && (
        <NewFlowDialog
          onClose={() => {
            setNewDialog(false);
            setCreateError("");
          }}
          onCreate={handleCreateFlow}
          busy={creating}
          error={createError}
        />
      )}
    </div>
  );
}

import { useEffect, useState } from "react";
import { NODE_META } from "../flow";
import { Trash2 } from "lucide-react";

function Field({ label, value, onChange, type = "text", min, max, step }) {
  return (
    <label className="field">
      <span>{label}</span>
      <input
        type={type}
        value={value ?? ""}
        min={min}
        max={max}
        step={step}
        onChange={(event) =>
          onChange(
            type === "number"
              ? event.target.value === ""
                ? ""
                : Number(event.target.value)
              : event.target.value
          )
        }
      />
    </label>
  );
}

export default function NodeInspector({
  nodeId,
  node,
  onUpdate,
  onDelete
}) {
  const [conditionsText, setConditionsText] = useState("");

  useEffect(() => {
    if (node?.type === "branch") {
      setConditionsText(
        JSON.stringify(node.conditions || [], null, 2)
      );
    }
  }, [nodeId]);

  if (!node) {
    return (
      <div className="inspector-empty">
        <div className="inspector-empty-icon">↖</div>
        <strong>Select a node</strong>
        <p>Choose a node on the canvas to edit its configuration.</p>
      </div>
    );
  }

  const meta = NODE_META[node.type];

  const update = (patch) => onUpdate(nodeId, { ...node, ...patch });

  return (
    <div className="inspector">
      <div className="inspector-title">
        <div>
          <span className="eyebrow">NODE CONFIGURATION</span>
          <h3>{meta?.title || node.type}</h3>
          <code>{nodeId}</code>
        </div>
        <button
          className="icon-button danger"
          title="Delete node"
          onClick={() => onDelete(nodeId)}
          type="button"
        >
          <Trash2 size={16} />
        </button>
      </div>

      {node.type === "prompt" && (
        <>
          <Field
            label="Prompt text"
            value={node.text}
            onChange={(text) => update({ text })}
          />
          <div className="help-note">
            Connect the Next handle to the node that follows this prompt.
          </div>
        </>
      )}

      {node.type === "collect" && (
        <>
          <Field
            label="Timeout (seconds)"
            type="number"
            min="0.1"
            step="0.5"
            value={node.timeout_seconds}
            onChange={(timeout_seconds) => update({ timeout_seconds })}
          />
          <Field
            label="Maximum retries"
            type="number"
            min="0"
            step="1"
            value={node.max_retries}
            onChange={(max_retries) => update({ max_retries })}
          />
          <Field
            label="Save caller input as"
            value={node.save_as}
            onChange={(save_as) => update({ save_as })}
          />
          <div className="help-note">
            Connect Input received and No input handles separately. The
            runtime enforces the retry limit.
          </div>
        </>
      )}

      {node.type === "ai_intent" && (
        <>
          <Field
            label="Intents (comma separated)"
            value={(node.intents || []).join(", ")}
            onChange={(value) => {
              const intents = value
                .split(",")
                .map((item) => item.trim())
                .filter(Boolean);

              update({ intents });
            }}
          />
          <Field
            label="Confidence threshold"
            type="number"
            min="0"
            max="1"
            step="0.05"
            value={node.confidence_threshold}
            onChange={(confidence_threshold) =>
              update({ confidence_threshold })
            }
          />
          <div className="help-note">
            Connect one output handle for every intent, plus Fallback.
            Intent names must be unique; fallback is reserved.
          </div>
        </>
      )}

      {node.type === "branch" && (
        <>
          <label className="field">
            <span>Conditions (JSON array)</span>
            <textarea
              rows={10}
              spellCheck="false"
              value={conditionsText}
              onChange={(event) => setConditionsText(event.target.value)}
            />
          </label>
          <button
            className="button secondary full-width"
            type="button"
            onClick={() => {
              try {
                const conditions = JSON.parse(conditionsText);
                if (!Array.isArray(conditions)) {
                  throw new Error("Conditions must be a JSON array.");
                }
                update({ conditions });
              } catch (error) {
                window.alert(`Invalid conditions JSON: ${error.message}`);
              }
            }}
          >
            Apply conditions
          </button>
          <div className="help-note">
            Supported operators: eq, neq, contains, gt, gte, lt, lte.
            Connect each Rule handle and the Default handle.
          </div>
        </>
      )}

      {node.type === "transfer" && (
        <Field
          label="Transfer queue"
          value={node.queue_name}
          onChange={(queue_name) => update({ queue_name })}
        />
      )}

      {node.type === "end" && (
        <Field
          label="End reason"
          value={node.reason}
          onChange={(reason) => update({ reason })}
        />
      )}
    </div>
  );
}

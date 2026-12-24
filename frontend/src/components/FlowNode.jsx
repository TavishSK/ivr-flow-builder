import { Handle, Position } from "@xyflow/react";
import { NODE_META, linksForNode } from "../flow";

export default function FlowNode({ id, data, selected }) {
  const node = data.node;
  const meta = NODE_META[node.type] || NODE_META.prompt;
  const links = linksForNode(node);

  let summary = "";

  switch (node.type) {
    case "prompt":
      summary = node.text || "No prompt text";
      break;
    case "collect":
      summary = `${node.timeout_seconds}s timeout · ${node.max_retries} retries · saves to ${node.save_as}`;
      break;
    case "ai_intent":
      summary = `Intents: ${(node.intents || []).join(", ") || "none"}`;
      break;
    case "branch":
      summary = `${(node.conditions || []).length} condition(s)`;
      break;
    case "transfer":
      summary = `Queue: ${node.queue_name}`;
      break;
    case "end":
      summary = `Reason: ${node.reason}`;
      break;
    default:
      summary = "";
  }

  return (
    <div className={`ivr-node ${meta.color} ${selected ? "selected" : ""}`}>
      <Handle
        type="target"
        position={Position.Left}
        id="target"
        className="node-handle target-handle"
      />

      <div className="node-heading">
        <span className={`node-symbol ${meta.color}`}>{meta.symbol}</span>
        <div className="node-heading-copy">
          <strong>{meta.title}</strong>
          <small>{id}</small>
        </div>
        {data.isStart && <span className="start-pill">START</span>}
      </div>

      <p className="node-summary">{summary}</p>

      {links.length > 0 && (
        <div className="node-outputs">
          {links.map((link, index) => (
            <div className="node-output" key={link.handle}>
              <span>{link.label}</span>
              <Handle
                type="source"
                position={Position.Right}
                id={link.handle}
                className="node-handle source-handle"
                style={{
                  top: `${((index + 1) / (links.length + 1)) * 100}%`
                }}
              />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

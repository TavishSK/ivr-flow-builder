import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import NodeInspector from "./NodeInspector";

afterEach(() => {
  cleanup();
});

describe("Node configuration inspector", () => {
  it("updates prompt text", () => {
    const node = {
      type: "prompt",
      text: "Original prompt",
      next: "finish"
    };
    const onUpdate = vi.fn();

    render(
      <NodeInspector
        nodeId="greeting"
        node={node}
        onUpdate={onUpdate}
        onDelete={vi.fn()}
      />
    );

    fireEvent.change(screen.getByLabelText("Prompt text"), {
      target: { value: "Updated prompt" }
    });

    expect(onUpdate).toHaveBeenCalledWith("greeting", {
      ...node,
      text: "Updated prompt"
    });
  });

  it("updates numeric collect settings", () => {
    const node = {
      type: "collect",
      timeout_seconds: 8,
      max_retries: 2,
      next: "next",
      no_input: "end",
      save_as: "reply"
    };
    const onUpdate = vi.fn();

    render(
      <NodeInspector
        nodeId="collect_reply"
        node={node}
        onUpdate={onUpdate}
        onDelete={vi.fn()}
      />
    );

    fireEvent.change(screen.getByLabelText("Timeout (seconds)"), {
      target: { value: "12" }
    });

    expect(onUpdate).toHaveBeenCalledWith("collect_reply", {
      ...node,
      timeout_seconds: 12
    });
  });

  it("parses AI intent names and updates confidence", () => {
    const node = {
      type: "ai_intent",
      intents: ["yes", "no"],
      confidence_threshold: 0.7,
      edges: {
        yes: "accepted",
        no: "rejected",
        fallback: "clarify"
      }
    };
    const onUpdate = vi.fn();

    render(
      <NodeInspector
        nodeId="classify"
        node={node}
        onUpdate={onUpdate}
        onDelete={vi.fn()}
      />
    );

    fireEvent.change(screen.getByLabelText("Intents (comma separated)"), {
      target: { value: "yes, no, callback" }
    });

    expect(onUpdate).toHaveBeenCalledWith("classify", {
      ...node,
      intents: ["yes", "no", "callback"]
    });

    fireEvent.change(screen.getByLabelText("Confidence threshold"), {
      target: { value: "0.85" }
    });

    expect(onUpdate).toHaveBeenLastCalledWith("classify", {
      ...node,
      confidence_threshold: 0.85
    });
  });

  it("applies valid branch condition JSON", () => {
    const node = {
      type: "branch",
      conditions: [
        {
          field: "reply",
          operator: "eq",
          value: "yes",
          target: "accepted"
        }
      ],
      default: "rejected"
    };
    const onUpdate = vi.fn();

    render(
      <NodeInspector
        nodeId="decision"
        node={node}
        onUpdate={onUpdate}
        onDelete={vi.fn()}
      />
    );

    const conditions = [
      {
        field: "reply",
        operator: "contains",
        value: "yes",
        target: "accepted"
      }
    ];

    fireEvent.change(screen.getByLabelText("Conditions (JSON array)"), {
      target: { value: JSON.stringify(conditions, null, 2) }
    });

    fireEvent.click(
      screen.getByRole("button", { name: "Apply conditions" })
    );

    expect(onUpdate).toHaveBeenCalledWith("decision", {
      ...node,
      conditions
    });
  });

  it("updates transfer queue name", () => {
    const node = {
      type: "transfer",
      queue_name: "support"
    };
    const onUpdate = vi.fn();

    render(
      <NodeInspector
        nodeId="human_transfer"
        node={node}
        onUpdate={onUpdate}
        onDelete={vi.fn()}
      />
    );

    fireEvent.change(screen.getByLabelText("Transfer queue"), {
      target: { value: "billing" }
    });

    expect(onUpdate).toHaveBeenCalledWith("human_transfer", {
      ...node,
      queue_name: "billing"
    });
  });

  it("updates end reason", () => {
    const node = {
      type: "end",
      reason: "completed"
    };
    const onUpdate = vi.fn();

    render(
      <NodeInspector
        nodeId="finish"
        node={node}
        onUpdate={onUpdate}
        onDelete={vi.fn()}
      />
    );

    fireEvent.change(screen.getByLabelText("End reason"), {
      target: { value: "accepted" }
    });

    expect(onUpdate).toHaveBeenCalledWith("finish", {
      ...node,
      reason: "accepted"
    });
  });

  it("requests deletion of the selected node", () => {
    const onDelete = vi.fn();

    render(
      <NodeInspector
        nodeId="greeting"
        node={{
          type: "prompt",
          text: "Hello",
          next: "finish"
        }}
        onUpdate={vi.fn()}
        onDelete={onDelete}
      />
    );

    fireEvent.click(screen.getByTitle("Delete node"));

    expect(onDelete).toHaveBeenCalledWith("greeting");
  });
});

import { describe, expect, it } from "vitest";
import {
  createDefaultFlow,
  createNode,
  graphFromFlow,
  graphToFlow,
  linksForNode,
  NODE_TYPES
} from "./flow";

const exampleFlow = {
  start: "welcome",
  nodes: {
    welcome: {
      type: "prompt",
      text: "Welcome.",
      next: "collect"
    },
    collect: {
      type: "collect",
      timeout_seconds: 8,
      max_retries: 2,
      next: "intent",
      no_input: "unanswered",
      save_as: "reply"
    },
    intent: {
      type: "ai_intent",
      intents: ["yes", "no"],
      confidence_threshold: 0.7,
      edges: {
        yes: "branch",
        no: "transfer",
        fallback: "clarify"
      }
    },
    branch: {
      type: "branch",
      conditions: [
        {
          field: "reply",
          operator: "eq",
          value: "yes",
          target: "done"
        }
      ],
      default: "transfer"
    },
    clarify: {
      type: "prompt",
      text: "Please clarify.",
      next: "transfer"
    },
    transfer: {
      type: "transfer",
      queue_name: "support"
    },
    done: {
      type: "end",
      reason: "accepted"
    },
    unanswered: {
      type: "end",
      reason: "no_input"
    }
  }
};

describe("IVR flow helpers", () => {
  it("creates a valid two-node default flow", () => {
    const flow = createDefaultFlow();

    expect(flow.start).toBe("greeting");
    expect(flow.nodes.greeting.type).toBe("prompt");
    expect(flow.nodes.greeting.next).toBe("finish");
    expect(flow.nodes.finish.type).toBe("end");
  });

  it("supports all six backend node types", () => {
    expect(NODE_TYPES).toEqual([
      "prompt",
      "collect",
      "ai_intent",
      "branch",
      "transfer",
      "end"
    ]);

    for (const type of NODE_TYPES) {
      expect(createNode(type).type).toBe(type);
    }
  });

  it("creates correct output handles for collect nodes", () => {
    expect(linksForNode(exampleFlow.nodes.collect)).toEqual([
      {
        handle: "next",
        label: "Input received",
        target: "intent"
      },
      {
        handle: "no_input",
        label: "No input",
        target: "unanswered"
      }
    ]);
  });

  it("creates intent and fallback output handles", () => {
    expect(
      linksForNode(exampleFlow.nodes.intent).map((link) => link.handle)
    ).toEqual([
      "intent:yes",
      "intent:no",
      "fallback"
    ]);
  });

  it("creates condition and default branch handles", () => {
    expect(
      linksForNode(exampleFlow.nodes.branch).map((link) => link.handle)
    ).toEqual([
      "condition:0",
      "default"
    ]);
  });

  it("converts a flow into a graph and back without losing configuration", () => {
    const graph = graphFromFlow(exampleFlow);
    const restored = graphToFlow(
      graph.nodes,
      graph.edges,
      graph.start
    );

    expect(restored).toEqual(exampleFlow);
  });

  it("preserves the selected start node", () => {
    const graph = graphFromFlow(exampleFlow);
    const restored = graphToFlow(
      graph.nodes,
      graph.edges,
      "collect"
    );

    expect(restored.start).toBe("collect");
  });

  it("creates graph connections for every configured edge", () => {
    const graph = graphFromFlow(exampleFlow);

    expect(graph.nodes).toHaveLength(8);
    expect(graph.edges.length).toBeGreaterThan(0);
    expect(
      graph.edges.every(
        (edge) => edge.source && edge.target && edge.sourceHandle
      )
    ).toBe(true);
  });
});

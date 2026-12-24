export const NODE_TYPES = [
  "prompt",
  "collect",
  "ai_intent",
  "branch",
  "transfer",
  "end"
];

export const NODE_META = {
  prompt: {
    title: "Prompt",
    description: "Play a message to the caller.",
    color: "violet",
    symbol: "P"
  },
  collect: {
    title: "Collect input",
    description: "Wait for caller input with a timeout.",
    color: "blue",
    symbol: "I"
  },
  ai_intent: {
    title: "AI intent",
    description: "Classify caller intent using local AI.",
    color: "purple",
    symbol: "AI"
  },
  branch: {
    title: "Branch",
    description: "Route using saved session variables.",
    color: "amber",
    symbol: "?"
  },
  transfer: {
    title: "Transfer",
    description: "Transfer the simulated call to a queue.",
    color: "green",
    symbol: "T"
  },
  end: {
    title: "End",
    description: "Terminate the IVR session.",
    color: "slate",
    symbol: "E"
  }
};

export function createDefaultFlow() {
  return {
    start: "greeting",
    nodes: {
      greeting: {
        type: "prompt",
        text: "Welcome to your IVR service. How may we help you?",
        next: "finish"
      },
      finish: {
        type: "end",
        reason: "completed"
      }
    }
  };
}

export function createNode(type) {
  const defaults = {
    prompt: {
      type: "prompt",
      text: "Enter your prompt message here.",
      next: ""
    },
    collect: {
      type: "collect",
      timeout_seconds: 8,
      max_retries: 2,
      next: "",
      no_input: "",
      save_as: "caller_input"
    },
    ai_intent: {
      type: "ai_intent",
      intents: ["yes", "no"],
      confidence_threshold: 0.7,
      edges: {
        yes: "",
        no: "",
        fallback: ""
      }
    },
    branch: {
      type: "branch",
      conditions: [
        {
          field: "caller_input",
          operator: "eq",
          value: "yes",
          target: ""
        }
      ],
      default: ""
    },
    transfer: {
      type: "transfer",
      queue_name: "customer_support"
    },
    end: {
      type: "end",
      reason: "completed"
    }
  };

  return JSON.parse(JSON.stringify(defaults[type]));
}

export function linksForNode(node) {
  if (!node) return [];

  if (node.type === "prompt") {
    return [{ handle: "next", label: "Next", target: node.next }];
  }

  if (node.type === "collect") {
    return [
      { handle: "next", label: "Input received", target: node.next },
      { handle: "no_input", label: "No input", target: node.no_input }
    ];
  }

  if (node.type === "ai_intent") {
    const intents = Array.isArray(node.intents) ? node.intents : [];

    return [
      ...intents.map((intent) => ({
        handle: `intent:${intent}`,
        label: intent,
        target: node.edges?.[intent]
      })),
      {
        handle: "fallback",
        label: "Fallback",
        target: node.edges?.fallback
      }
    ];
  }

  if (node.type === "branch") {
    const conditions = Array.isArray(node.conditions)
      ? node.conditions
      : [];

    return [
      ...conditions.map((condition, index) => ({
        handle: `condition:${index}`,
        label: `Rule ${index + 1}`,
        target: condition.target
      })),
      {
        handle: "default",
        label: "Default",
        target: node.default
      }
    ];
  }

  return [];
}

export function graphFromFlow(flow) {
  const safeFlow = flow || createDefaultFlow();
  const entries = Object.entries(safeFlow.nodes || {});
  const columns = 3;

  const nodes = entries.map(([id, node], index) => ({
    id,
    type: "ivr",
    position: {
      x: 100 + (index % columns) * 330,
      y: 90 + Math.floor(index / columns) * 220
    },
    data: {
      node: JSON.parse(JSON.stringify(node))
    }
  }));

  const edges = [];

  for (const [id, node] of entries) {
    for (const link of linksForNode(node)) {
      if (!link.target) continue;

      edges.push({
        id: `${id}-${link.handle}-${link.target}`,
        source: id,
        target: link.target,
        sourceHandle: link.handle,
        type: "smoothstep",
        label: link.label,
        animated: false
      });
    }
  }

  return {
    nodes,
    edges,
    start: safeFlow.start || entries[0]?.[0] || ""
  };
}

export function graphToFlow(nodes, edges, start) {
  const flowNodes = {};

  for (const graphNode of nodes) {
    const node = JSON.parse(JSON.stringify(graphNode.data.node));
    const outgoing = edges.filter((edge) => edge.source === graphNode.id);

    const targetFor = (handle) =>
      outgoing.find((edge) => edge.sourceHandle === handle)?.target || "";

    if (node.type === "prompt") {
      node.next = targetFor("next");
    } else if (node.type === "collect") {
      node.next = targetFor("next");
      node.no_input = targetFor("no_input");
    } else if (node.type === "ai_intent") {
      const intentEdges = {};

      for (const intent of node.intents || []) {
        intentEdges[intent] = targetFor(`intent:${intent}`);
      }

      intentEdges.fallback = targetFor("fallback");
      node.edges = intentEdges;
    } else if (node.type === "branch") {
      node.conditions = (node.conditions || []).map(
        (condition, index) => ({
          ...condition,
          target: targetFor(`condition:${index}`)
        })
      );
      node.default = targetFor("default");
    }

    flowNodes[graphNode.id] = node;
  }

  return {
    start,
    nodes: flowNodes
  };
}

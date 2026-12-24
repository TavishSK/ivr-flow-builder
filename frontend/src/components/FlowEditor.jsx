import { useCallback, useEffect, useMemo, useState } from "react";
import {
  addEdge,
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  useEdgesState,
  useNodesState
} from "@xyflow/react";
import { MarkerType } from "@xyflow/react";
import {
  AlertCircle,
  CheckCircle2,
  Download,
  Plus,
  Sparkles
} from "lucide-react";
import FlowNode from "./FlowNode";
import NodeInspector from "./NodeInspector";
import {
  createNode,
  graphFromFlow,
  graphToFlow,
  NODE_META,
  NODE_TYPES
} from "../flow";

const nodeTypes = { ivr: FlowNode };

export default function FlowEditor({
  flow,
  onChange,
  validationMessage
}) {
  const initialGraph = useMemo(
    () => graphFromFlow(flow),
    // A new editor instance is mounted for each loaded version.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    []
  );

  const [nodes, setNodes, onNodesChange] = useNodesState(
    initialGraph.nodes.map((node) => ({
      ...node,
      data: {
        ...node.data,
        isStart: node.id === initialGraph.start
      }
    }))
  );

  const [edges, setEdges, onEdgesChange] = useEdgesState(
    initialGraph.edges.map((edge) => ({
      ...edge,
      markerEnd: { type: MarkerType.ArrowClosed }
    }))
  );

  const [start, setStart] = useState(initialGraph.start);
  const [selectedNodeId, setSelectedNodeId] = useState(null);
  const [addType, setAddType] = useState("prompt");

  const currentFlow = useMemo(
    () => graphToFlow(nodes, edges, start),
    [nodes, edges, start]
  );

  useEffect(() => {
    onChange(currentFlow);
  }, [currentFlow, onChange]);

  const selectedGraphNode = nodes.find(
    (node) => node.id === selectedNodeId
  );

  const onConnect = useCallback(
    (connection) => {
      if (!connection.source || !connection.target) return;

      setEdges((current) =>
        addEdge(
          {
            ...connection,
            id: `${connection.source}-${connection.sourceHandle || "out"}-${connection.target}-${Date.now()}`,
            type: "smoothstep",
            markerEnd: { type: MarkerType.ArrowClosed }
          },
          current
        )
      );
    },
    [setEdges]
  );

  const updateNode = (id, updatedNode) => {
    setNodes((current) =>
      current.map((node) =>
        node.id === id
          ? {
              ...node,
              data: { ...node.data, node: updatedNode }
            }
          : node
      )
    );
  };

  const deleteNode = (id) => {
    if (id === start) {
      window.alert("Choose another start node before deleting this node.");
      return;
    }

    setNodes((current) => current.filter((node) => node.id !== id));
    setEdges((current) =>
      current.filter((edge) => edge.source !== id && edge.target !== id)
    );
    setSelectedNodeId(null);
  };

  const addNewNode = () => {
    const baseId = `${addType}_${Date.now().toString(36)}`;
    const newNode = {
      id: baseId,
      type: "ivr",
      position: {
        x: 120 + (nodes.length % 3) * 320,
        y: 100 + Math.floor(nodes.length / 3) * 230
      },
      data: { node: createNode(addType) }
    };

    setNodes((current) => [...current, newNode]);
    setSelectedNodeId(baseId);
  };

  const exportFlow = () => {
    const data = {
      start,
      nodes: currentFlow.nodes
    };

    const blob = new Blob(
      [JSON.stringify(data, null, 2)],
      { type: "application/json" }
    );
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "ivr-flow.json";
    anchor.click();
    URL.revokeObjectURL(url);
  };

  const handleStartChange = (event) => {
    const id = event.target.value;
    setStart(id);
    setNodes((current) =>
      current.map((node) => ({
        ...node,
        data: {
          ...node.data,
          isStart: node.id === id
        }
      }))
    );
  };

  return (
    <div className="editor-layout">
      <section className="canvas-section">
        <div className="canvas-toolbar">
          <div className="canvas-toolbar-left">
            <span className="eyebrow">FLOW CANVAS</span>
            <span className="canvas-count">
              {nodes.length} nodes · {edges.length} connections
            </span>
          </div>

          <div className="canvas-toolbar-right">
            <select
              className="compact-select"
              value={start}
              onChange={handleStartChange}
              aria-label="Start node"
            >
              {nodes.map((node) => (
                <option key={node.id} value={node.id}>
                  Start: {node.id}
                </option>
              ))}
            </select>

            <select
              className="compact-select add-select"
              value={addType}
              onChange={(event) => setAddType(event.target.value)}
              aria-label="Node type to add"
            >
              {NODE_TYPES.map((type) => (
                <option key={type} value={type}>
                  Add {NODE_META[type].title}
                </option>
              ))}
            </select>

            <button
              className="button primary small"
              onClick={addNewNode}
              type="button"
            >
              <Plus size={15} />
              Add node
            </button>

            <button
              className="icon-button"
              onClick={exportFlow}
              title="Export flow JSON"
              type="button"
            >
              <Download size={16} />
            </button>
          </div>
        </div>

        {validationMessage && (
          <div className="validation-banner">
            <AlertCircle size={16} />
            <span>{validationMessage}</span>
          </div>
        )}

        <div className="flow-canvas">
          <ReactFlow
            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onNodeClick={(_, node) => setSelectedNodeId(node.id)}
            onPaneClick={() => setSelectedNodeId(null)}
            fitView
            fitViewOptions={{ padding: 0.24 }}
            deleteKeyCode={["Backspace", "Delete"]}
            connectionLineStyle={{ strokeWidth: 2 }}
            defaultEdgeOptions={{
              type: "smoothstep",
              markerEnd: { type: MarkerType.ArrowClosed }
            }}
          >
            <Background color="#cbd5e1" gap={22} size={1} />
            <MiniMap
              nodeColor={(node) =>
                NODE_META[node.data?.node?.type]?.color === "green"
                  ? "#16a34a"
                  : "#64748b"
              }
              maskColor="rgba(15, 23, 42, 0.08)"
            />
            <Controls />
          </ReactFlow>
        </div>

        <div className="canvas-footer">
          <div>
            <CheckCircle2 size={14} />
            <span>Server-side validation runs when you save a version.</span>
          </div>
          <span>Drag nodes · Connect handles · Select to configure</span>
        </div>
      </section>

      <aside className="inspector-panel">
        <div className="inspector-panel-heading">
          <div>
            <span className="eyebrow">PROPERTIES</span>
            <h3>Configuration</h3>
          </div>
          <Sparkles size={17} className="muted-icon" />
        </div>

        <NodeInspector
          key={selectedGraphNode?.id || "empty"}
          nodeId={selectedGraphNode?.id}
          node={selectedGraphNode?.data?.node}
          onUpdate={updateNode}
          onDelete={deleteNode}
        />

        <div className="connection-help">
          <strong>Connection guide</strong>
          <p>
            Drag from a small circle on a node's right edge to a circle on
            another node's left edge. Each output represents a runtime path.
          </p>
        </div>
      </aside>
    </div>
  );
}

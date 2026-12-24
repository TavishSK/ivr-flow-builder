import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import App from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" }
  });
}

describe("Selected flow restoration", () => {
  it("restores the selected flow and opens its simulator after refresh", async () => {
    const flowId = "new_ivr_flow";

    const flowContent = {
      start: "greeting",
      nodes: {
        greeting: {
          type: "prompt",
          text: "Welcome.",
          next: "finish"
        },
        finish: {
          type: "end",
          reason: "completed"
        }
      }
    };

    sessionStorage.setItem("ivr_access_token", "test-access-token");
    sessionStorage.setItem("ivr_selected_flow", flowId);

    const fetchMock = vi.fn(async (url, options = {}) => {
      if (url === "/api/auth/me") {
        return jsonResponse({ email: "demo@ivr.local" });
      }

      if (String(url).startsWith("/api/flows?")) {
        return jsonResponse({
          items: [
            {
              flow_id: flowId,
              name: "New IVR flow",
              description: "Navigation regression test"
            }
          ],
          total: 1,
          limit: 100,
          offset: 0
        });
      }

      if (url === `/api/flows/${flowId}`) {
        return jsonResponse({
          flow_id: flowId,
          name: "New IVR flow",
          description: "Navigation regression test",
          published_version: 2,
          latest_version: {
            version: 2,
            is_published: true,
            flow: flowContent
          }
        });
      }

      if (url === `/api/flows/${flowId}/versions`) {
        return jsonResponse({
          items: [
            {
              version: 2,
              is_published: true,
              flow: flowContent
            },
            {
              version: 1,
              is_published: false,
              flow: flowContent
            }
          ],
          total: 2,
          limit: 50,
          offset: 0
        });
      }

      return jsonResponse(
        { detail: `Unexpected request: ${url}` },
        404
      );
    });

    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    expect(
      await screen.findByRole("heading", {
        name: /Design your next conversation/i
      })
    ).toBeInTheDocument();

    const builderButton = screen.getByRole("button", {
      name: /Flow builder/i
    });
    const simulatorButton = screen.getByRole("button", {
      name: /Simulator/i
    });

    expect(builderButton).toBeEnabled();
    expect(simulatorButton).toBeEnabled();

    expect(
      sessionStorage.getItem("ivr_selected_flow")
    ).toBe(flowId);

    fireEvent.click(builderButton);

    expect(
      await screen.findByText("VISUAL WORKFLOW EDITOR")
    ).toBeInTheDocument();

    fireEvent.click(simulatorButton);

    expect(
      await screen.findByRole("heading", {
        name: /Call simulator/i
      })
    ).toBeInTheDocument();

    const flowIdLabel = screen.getByText("FLOW ID");
    expect(flowIdLabel.parentElement).toHaveTextContent(flowId);
  });
});

import { afterEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor
} from "@testing-library/react";
import App from "./App";

vi.mock("./components/FlowEditor", () => ({
  default: function MockFlowEditor({ flow, onChange }) {
    return (
      <div data-testid="mock-flow-editor">
        <p data-testid="mock-prompt">
          {flow.nodes.greeting.text}
        </p>
        <button
          type="button"
          onClick={() =>
            onChange({
              ...flow,
              nodes: {
                ...flow.nodes,
                greeting: {
                  ...flow.nodes.greeting,
                  text: "Updated prompt for version two."
                }
              }
            })
          }
        >
          Change prompt for test
        </button>
      </div>
    );
  }
}));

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

describe("Flow version workflow", () => {
  it("saves a new version, switches versions and publishes it", async () => {
    const flowId = "frontend_workflow_test";

    const versionOneFlow = {
      start: "greeting",
      nodes: {
        greeting: {
          type: "prompt",
          text: "Original prompt.",
          next: "finish"
        },
        finish: {
          type: "end",
          reason: "completed"
        }
      }
    };

    const versions = [
      {
        id: 1,
        flow_id: flowId,
        version: 1,
        is_published: false,
        created_at: "2026-12-24T10:00:00Z",
        flow: versionOneFlow
      }
    ];

    let publishedVersion = null;

    const latestVersion = () =>
      [...versions].sort((a, b) => b.version - a.version)[0];

    const flowDetail = () => ({
      flow_id: flowId,
      name: "Frontend workflow test",
      description: "Automated version workflow",
      latest_version: latestVersion(),
      published_version: publishedVersion
    });

    const fetchMock = vi.fn(async (url, options = {}) => {
      const method = options.method || "GET";

      if (url === "/api/auth/login") {
        return jsonResponse({
          access_token: "workflow-test-token",
          token_type: "bearer",
          expires_in: 3600
        });
      }

      if (url === "/api/auth/me") {
        return jsonResponse({ email: "demo@ivr.local" });
      }

      if (String(url).startsWith("/api/flows?")) {
        return jsonResponse({
          items: [
            {
              flow_id: flowId,
              name: "Frontend workflow test",
              description: "Automated version workflow"
            }
          ],
          total: 1,
          limit: 100,
          offset: 0
        });
      }

      if (url === `/api/flows/${flowId}` && method === "GET") {
        return jsonResponse(flowDetail());
      }

      if (
        url === `/api/flows/${flowId}/versions` &&
        method === "GET"
      ) {
        return jsonResponse({
          items: [...versions].sort(
            (a, b) => b.version - a.version
          ),
          total: versions.length,
          limit: 50,
          offset: 0
        });
      }

      const versionMatch = url.match(
        new RegExp(`^/api/flows/${flowId}/versions/(\\d+)$`)
      );

      if (versionMatch && method === "GET") {
        const version = versions.find(
          (item) => item.version === Number(versionMatch[1])
        );

        return version
          ? jsonResponse(version)
          : jsonResponse({ detail: "Version not found." }, 404);
      }

      if (
        url === `/api/flows/${flowId}/versions` &&
        method === "POST"
      ) {
        const body = JSON.parse(options.body);
        const versionNumber =
          Math.max(...versions.map((item) => item.version)) + 1;

        const record = {
          id: versionNumber,
          flow_id: flowId,
          version: versionNumber,
          is_published: false,
          created_at: "2026-12-24T11:00:00Z",
          flow: {
            start: body.start,
            nodes: body.nodes
          }
        };

        versions.push(record);
        return jsonResponse(record, 201);
      }

      const publishMatch = url.match(
        new RegExp(
          `^/api/flows/${flowId}/versions/(\\d+)/publish$`
        )
      );

      if (publishMatch && method === "POST") {
        const versionNumber = Number(publishMatch[1]);
        const record = versions.find(
          (item) => item.version === versionNumber
        );

        if (!record) {
          return jsonResponse(
            { detail: "Version not found." },
            404
          );
        }

        versions.forEach((item) => {
          item.is_published = item.version === versionNumber;
        });

        publishedVersion = versionNumber;
        return jsonResponse(record);
      }

      return jsonResponse(
        { detail: `Unexpected request: ${method} ${url}` },
        404
      );
    });

    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    fireEvent.change(screen.getByLabelText(/Password/i), {
      target: { value: "test-password" }
    });

    fireEvent.click(
      screen.getByRole("button", { name: /Sign in/i })
    );

    await screen.findByRole("heading", {
      name: /Design your next conversation/i
    });

    fireEvent.click(
      screen.getByRole("button", {
        name: /Frontend workflow test/i
      })
    );

    expect(
      await screen.findByTestId("mock-prompt")
    ).toHaveTextContent("Original prompt.");

    fireEvent.click(
      screen.getByRole("button", {
        name: /Change prompt for test/i
      })
    );

    expect(screen.getByTestId("mock-prompt")).toHaveTextContent(
      "Updated prompt for version two."
    );

    fireEvent.click(
      screen.getByRole("button", { name: /Save version/i })
    );

    await waitFor(() => {
      expect(
        screen.getByRole("combobox")
      ).toHaveValue("2");
    });

    expect(versions).toHaveLength(2);
    expect(versions[1].flow.nodes.greeting.text).toBe(
      "Updated prompt for version two."
    );

    const versionSelector = screen.getByRole("combobox");

    fireEvent.change(versionSelector, {
      target: { value: "1" }
    });

    await waitFor(() => {
      expect(screen.getByTestId("mock-prompt")).toHaveTextContent(
        "Original prompt."
      );
    });

    fireEvent.change(versionSelector, {
      target: { value: "2" }
    });

    await waitFor(() => {
      expect(screen.getByTestId("mock-prompt")).toHaveTextContent(
        "Updated prompt for version two."
      );
    });

    fireEvent.click(
      screen.getByRole("button", { name: /Publish/i })
    );

    await waitFor(() => {
      expect(publishedVersion).toBe(2);
    });

    expect(
      await screen.findByText("Published")
    ).toBeInTheDocument();

    expect(versions.find((item) => item.version === 1).is_published)
      .toBe(false);

    expect(versions.find((item) => item.version === 2).is_published)
      .toBe(true);
  });
});

import { afterEach, describe, expect, it, vi } from "vitest";
import { api, websocketUrl } from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
});

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json"
    }
  });
}

describe("API client", () => {
  it("sends bearer authentication and JSON request bodies", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({ flow_id: "test_flow" }, 201)
    );
    vi.stubGlobal("fetch", fetchMock);

    const result = await api("/api/flows", {
      token: "test-jwt",
      method: "POST",
      body: {
        flow_id: "test_flow"
      }
    });

    expect(result.flow_id).toBe("test_flow");

    const [url, options] = fetchMock.mock.calls[0];

    expect(url).toBe("/api/flows");
    expect(options.method).toBe("POST");
    expect(options.headers.get("Authorization")).toBe(
      "Bearer test-jwt"
    );
    expect(options.headers.get("Content-Type")).toBe(
      "application/json"
    );
    expect(JSON.parse(options.body)).toEqual({
      flow_id: "test_flow"
    });
  });

  it("converts flow validation errors into readable messages", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(
        {
          detail: {
            code: "flow_validation_failed",
            message: "The flow failed server-side validation.",
            issues: [
              {
                node_id: "greeting",
                message: "Target node does not exist."
              },
              {
                node_id: "collect",
                message: "No input edge is required."
              }
            ]
          }
        },
        422
      )
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      api("/api/flows", {
        method: "POST",
        body: {}
      })
    ).rejects.toThrow(
      "greeting: Target node does not exist.\ncollect: No input edge is required."
    );
  });

  it("reports authentication errors from the backend", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(
          { detail: "Invalid email or password." },
          401
        )
      )
    );

    await expect(
      api("/api/auth/login", {
        method: "POST",
        body: {
          email: "demo@ivr.local",
          password: "incorrect"
        }
      })
    ).rejects.toThrow("Invalid email or password.");
  });

  it("constructs the WebSocket URL using the current page protocol", () => {
    expect(
      websocketUrl("/api/sessions/test-session/ws")
    ).toBe(
      `ws://${window.location.host}/api/sessions/test-session/ws`
    );
  });
});

import {
  afterEach,
  describe,
  expect,
  it,
  vi
} from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen
} from "@testing-library/react";
import App from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json"
    }
  });
}

describe("Application authentication", () => {
  it("authenticates and loads the workspace", async () => {
    const fetchMock = vi.fn(async (url, options = {}) => {
      if (url === "/api/auth/login") {
        return jsonResponse({
          access_token: "test-access-token",
          token_type: "bearer",
          expires_in: 3600
        });
      }

      if (url === "/api/auth/me") {
        const headers = new Headers(options.headers);

        if (
          headers.get("Authorization") !==
          "Bearer test-access-token"
        ) {
          return jsonResponse(
            { detail: "Authentication required." },
            401
          );
        }

        return jsonResponse({
          email: "demo@ivr.local"
        });
      }

      if (String(url).startsWith("/api/flows?")) {
        return jsonResponse({
          items: [],
          total: 0,
          limit: 100,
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

    fireEvent.change(
      screen.getByLabelText(/Password/i),
      {
        target: {
          value: "test-password"
        }
      }
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: /Sign in/i
      })
    );

    expect(
      await screen.findByRole("heading", {
        name: /Design your next conversation/i
      })
    ).toBeInTheDocument();

    expect(
      screen.getByText("demo@ivr.local")
    ).toBeInTheDocument();

    expect(
      sessionStorage.getItem("ivr_access_token")
    ).toBe("test-access-token");
  });

  it("shows a clear error when login fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(
          { detail: "Invalid email or password." },
          401
        )
      )
    );

    render(<App />);

    fireEvent.change(
      screen.getByLabelText(/Password/i),
      {
        target: {
          value: "wrong-password"
        }
      }
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: /Sign in/i
      })
    );

    expect(
      await screen.findByText("Invalid email or password.")
    ).toBeInTheDocument();
  });
});

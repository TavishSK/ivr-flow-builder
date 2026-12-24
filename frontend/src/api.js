export async function api(path, options = {}) {
  const {
    token,
    headers: customHeaders = {},
    body,
    ...requestOptions
  } = options;

  const headers = new Headers(customHeaders);

  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  let requestBody = body;

  if (body !== undefined && !(body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
    requestBody = JSON.stringify(body);
  }

  const response = await fetch(path, {
    ...requestOptions,
    headers,
    body: requestBody
  });

  if (response.status === 204) {
    return null;
  }

  const responseText = await response.text();
  let payload = null;

  if (responseText) {
    try {
      payload = JSON.parse(responseText);
    } catch {
      payload = { detail: responseText };
    }
  }

  if (!response.ok) {
    const detail = payload?.detail;
    let message = `Request failed (${response.status}).`;

    if (typeof detail === "string") {
      message = detail;
    } else if (detail && typeof detail === "object") {
      if (Array.isArray(detail.issues) && detail.issues.length > 0) {
        message = detail.issues
          .map((issue) =>
            [issue.node_id ? `${issue.node_id}:` : "", issue.message]
              .filter(Boolean)
              .join(" ")
          )
          .join("\n");
      } else if (detail.message) {
        message = detail.message;
      } else {
        message = JSON.stringify(detail);
      }
    } else if (payload?.message) {
      message = payload.message;
    }

    throw new Error(message);
  }

  return payload;
}

export function websocketUrl(path) {
  const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${scheme}//${window.location.host}${path}`;
}

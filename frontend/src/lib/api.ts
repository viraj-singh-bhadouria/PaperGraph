import type {
  DeletePaperResponse,
  HealthResponse,
  PaperGraph,
  PaperHistoryItem,
} from "@/types/papergraph";

const API_HEALTH_PATH = "/api/health";
const API_ARXIV_PATH = "/api/paper/arxiv";
const API_UPLOAD_PATH = "/api/paper/upload";
const API_PAPERS_PATH = "/api/papers";

export class ApiError extends Error {
  public readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function getApiBaseUrl(): string {
  const raw = process.env.NEXT_PUBLIC_API_BASE_URL?.trim() ?? "";
  if (!raw) {
    throw new ApiError(
      "NEXT_PUBLIC_API_BASE_URL is not configured. Copy .env.example to .env.local.",
      0
    );
  }
  return raw.replace(/\/+$/, "");
}

async function parseErrorDetail(response: Response): Promise<string> {
  try {
    const data: unknown = await response.json();
    if (
      typeof data === "object" &&
      data !== null &&
      "detail" in data &&
      typeof data.detail === "string" &&
      data.detail.trim().length > 0
    ) {
      return data.detail;
    }
  } catch {
    // Fall back to HTTP status text when body is not JSON.
  }
  return response.statusText || `Request failed with status ${response.status}.`;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${getApiBaseUrl()}${path}`;
  let response: Response;

  try {
    response = await fetch(url, init);
  } catch {
    throw new ApiError(
      "Unable to reach the PaperGraph backend. Verify the API server is running.",
      0
    );
  }

  if (!response.ok) {
    const message = await parseErrorDetail(response);
    throw new ApiError(message, response.status);
  }

  try {
    return (await response.json()) as T;
  } catch {
    throw new ApiError("Backend returned an invalid JSON response.", response.status);
  }
}

export async function checkHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>(API_HEALTH_PATH, {
    method: "GET",
  });
}

export async function analyzeArxivPaper(
  arxivInput: string,
  forceRefresh = false
): Promise<PaperGraph> {
  const trimmed = arxivInput.trim();
  if (!trimmed) {
    throw new ApiError("Please enter an arXiv URL or identifier.", 400);
  }

  return requestJson<PaperGraph>(API_ARXIV_PATH, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      arxiv_input: trimmed,
      force_refresh: forceRefresh,
    }),
  });
}

export async function uploadPaperPdf(
  file: File,
  forceRefresh = false
): Promise<PaperGraph> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("force_refresh", String(forceRefresh));

  return requestJson<PaperGraph>(API_UPLOAD_PATH, {
    method: "POST",
    body: formData,
  });
}

export async function fetchPaperHistory(
  limit = 50
): Promise<PaperHistoryItem[]> {
  return requestJson<PaperHistoryItem[]>(
    `${API_PAPERS_PATH}?limit=${encodeURIComponent(String(limit))}`,
    { method: "GET" }
  );
}

export async function fetchCachedPaper(
  contentHash: string
): Promise<PaperGraph> {
  return requestJson<PaperGraph>(
    `${API_PAPERS_PATH}/${encodeURIComponent(contentHash)}`,
    { method: "GET" }
  );
}

export async function deleteCachedPaper(
  contentHash: string
): Promise<DeletePaperResponse> {
  return requestJson<DeletePaperResponse>(
    `${API_PAPERS_PATH}/${encodeURIComponent(contentHash)}`,
    { method: "DELETE" }
  );
}

const API_BASE = "/api/v1";

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: { Accept: "application/json", ...options.headers },
      ...options,
    });
  } catch {
    throw new ApiError("Не удалось связаться с сервером. Проверьте подключение и повторите попытку.", 0);
  }

  if (!response.ok) {
    let message = `Сервер вернул ошибку (${response.status}).`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      // Use the generic status message when the response is not JSON.
    }
    throw new ApiError(message, response.status);
  }

  if (response.status === 204) return null;
  return response.json();
}

export function getInquiries() {
  return request("/inquiries/");
}

export function importInquiriesCsv(file) {
  const formData = new FormData();
  formData.append("file", file);
  return request("/inquiries/import-csv", {
    method: "POST",
    body: formData,
  });
}

export function getInquiry(inquiryId) {
  return request(`/inquiries/${encodeURIComponent(inquiryId)}`);
}

export function analyzeInquiry(inquiryId) {
  return request(`/inquiries/${encodeURIComponent(inquiryId)}/analyze`, {
    method: "POST",
  });
}

export function getBusinessProfile() {
  return request("/business-profile");
}

export function updateBusinessProfile(profile) {
  return request("/business-profile", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(profile),
  });
}

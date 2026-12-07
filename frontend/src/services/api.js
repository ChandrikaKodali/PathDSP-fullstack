import axios from "axios";

export const API_BASE_URL =
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8001"
const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("pathdsp_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      const reqUrl = error.config?.url || "";
      if (!reqUrl.includes("/api/auth/login") && !reqUrl.includes("/api/auth/register")) {
        localStorage.removeItem("pathdsp_token");
        localStorage.removeItem("pathdsp_user");
        window.dispatchEvent(new Event("pathdsp:unauthorized"));
      }
    }
    return Promise.reject(error);
  }
);

export function getApiErrorMessage(err, fallback = "An unexpected error occurred.") {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
  }
  if (err?.message) return err.message;
  return fallback;
}

export default api;

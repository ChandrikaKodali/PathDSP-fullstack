import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi, beforeEach } from "vitest";
import LandingPage from "./pages/LandingPage";
import LoginPage from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";
import DashboardPage from "./pages/DashboardPage";
import PredictPage from "./pages/PredictPage";
import HistoryPage from "./pages/HistoryPage";
import { AuthProvider } from "./context/AuthContext";
import api from "./services/api";

vi.mock("./services/api", async () => {
  const actual = await vi.importActual("./services/api");
  return {
    ...actual,
    default: {
      get: vi.fn(),
      post: vi.fn(),
      put: vi.fn(),
      delete: vi.fn(),
    },
  };
});

describe("PathDSP Frontend Tests", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it("renders landing page hero, methodology, and disclaimer", () => {
    render(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );
    expect(
      screen.getByText("Understand Cancer Drug Sensitivity Through Explainable AI")
    ).toBeInTheDocument();
    expect(screen.getByText(/Scientific & Clinical Disclaimer/i)).toBeInTheDocument();
  });

  it("shows validation error when registration passwords do not match", async () => {
    render(
      <MemoryRouter>
        <AuthProvider>
          <RegisterPage />
        </AuthProvider>
      </MemoryRouter>
    );

    fireEvent.change(screen.getByPlaceholderText("Dr. Ada Lovelace"), {
      target: { value: "Jane Doe" },
    });
    fireEvent.change(screen.getByPlaceholderText("researcher@institute.org"), {
      target: { value: "jane@lab.org" },
    });
    fireEvent.change(screen.getByPlaceholderText("Min. 8 chars with letters & numbers"), {
      target: { value: "Password123" },
    });
    fireEvent.change(screen.getByPlaceholderText("Re-enter password"), {
      target: { value: "Mismatch123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Create Account/i }));

    expect(
      await screen.findByText(/Password and confirmation do not match/i)
    ).toBeInTheDocument();
  });

  it("displays API error on invalid login", async () => {
    api.post.mockRejectedValueOnce({
      response: { data: { detail: "Invalid email address or password." } },
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      </MemoryRouter>
    );

    fireEvent.change(screen.getByPlaceholderText("researcher@institute.org"), {
      target: { value: "bad@lab.org" },
    });
    fireEvent.change(screen.getByPlaceholderText("Enter your password"), {
      target: { value: "wrongpass1" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Sign In/i }));

    expect(
      await screen.findByText("Invalid email address or password.")
    ).toBeInTheDocument();
  });

  it("renders live dashboard statistics from backend API", async () => {
    api.get.mockImplementation((url) => {
      if (url === "/api/dashboard/summary") {
        return Promise.resolve({
          data: {
            total_predictions: 4,
            available_drugs: 30,
            available_cell_lines: 31,
            available_pathways: 196,
            model_status: "Ready",
            active_model_version: "pathdsp-fnn-v1.0",
            last_prediction_date: null,
            saved_reports: 4,
            model_overview: {
              architecture: "FNN(1040 -> 512 -> 256 -> 128 -> 1)",
              training_dataset: "GDSC",
              input_dim: 1040,
              pathway_count: 196,
              version: "pathdsp-fnn-v1.0",
            },
          },
        });
      }
      if (url === "/api/dashboard/recent-predictions") return Promise.resolve({ data: [] });
      if (url === "/api/dashboard/activity") {
        return Promise.resolve({
          data: { activity_over_time: [], drug_sensitivity_overview: [] },
        });
      }
      return Promise.resolve({ data: {} });
    });

    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    );

    expect(await screen.findByText("Welcome to PathDSP")).toBeInTheDocument();
    expect(screen.getByText("30")).toBeInTheDocument();
    expect(screen.getByText("Ready")).toBeInTheDocument();
  });

  it("renders prediction form and loads drugs and cell lines", async () => {
    api.get.mockImplementation((url) => {
      if (url === "/api/drugs") {
        return Promise.resolve({
          data: [
            {
              id: 1,
              drug_name: "Erlotinib",
              drug_identifier: "GDSC_1",
              smiles: "COCCOC1=CC2=C(C=C1OCCOC)C(=NC=N2)NC3=CC=CC(=C3)C#C",
              targets: ["EGFR"],
              dataset_source: "GDSC",
              has_chem_features: true,
              has_dgnet_features: true,
            },
          ],
        });
      }
      if (url === "/api/cell-lines") {
        return Promise.resolve({
          data: [
            {
              id: 1,
              cell_line_name: "A549",
              cell_line_identifier: "A549_LUNG",
              cancer_type: "Lung Adenocarcinoma",
              tissue_type: "Lung",
              dataset_source: "GDSC",
              has_expression: true,
              has_mutation: true,
              has_cnv: true,
            },
          ],
        });
      }
      return Promise.resolve({ data: {} });
    });

    render(
      <MemoryRouter>
        <PredictPage />
      </MemoryRouter>
    );

    expect(await screen.findByText(/Erlotinib \(GDSC_1\)/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Predict Drug Sensitivity/i })).toBeInTheDocument();
  });

  it("renders prediction history records", async () => {
    api.get.mockResolvedValueOnce({
      data: [
        {
          id: 12,
          drug_name: "Erlotinib",
          cell_line_name: "A549",
          predicted_response: 5.2345,
          model_version: "pathdsp-fnn-v1.0",
          created_at: "2026-12-01T10:00:00Z",
        },
      ],
    });

    render(
      <MemoryRouter>
        <HistoryPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText("Erlotinib")).toBeInTheDocument());
    expect(screen.getByText("A549")).toBeInTheDocument();
  });
});

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import api from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const raw = localStorage.getItem("pathdsp_user");
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });
  const [token, setToken] = useState(() => localStorage.getItem("pathdsp_token"));
  const [loading, setLoading] = useState(Boolean(localStorage.getItem("pathdsp_token")));

  const clearSession = useCallback(() => {
    localStorage.removeItem("pathdsp_token");
    localStorage.removeItem("pathdsp_user");
    setToken(null);
    setUser(null);
  }, []);

  const refreshProfile = useCallback(async () => {
    const activeToken = localStorage.getItem("pathdsp_token");
    if (!activeToken) {
      setLoading(false);
      return;
    }
    try {
      const { data } = await api.get("/api/auth/me");
      setUser(data);
      localStorage.setItem("pathdsp_user", JSON.stringify(data));
    } catch {
      clearSession();
    } finally {
      setLoading(false);
    }
  }, [clearSession]);

  useEffect(() => {
    refreshProfile();
    const onUnauthorized = () => clearSession();
    window.addEventListener("pathdsp:unauthorized", onUnauthorized);
    return () => window.removeEventListener("pathdsp:unauthorized", onUnauthorized);
  }, [refreshProfile, clearSession]);

  const login = async (email, password, rememberMe = false) => {
    const { data } = await api.post("/api/auth/login", {
      email,
      password,
      remember_me: rememberMe,
    });
    localStorage.setItem("pathdsp_token", data.access_token);
    localStorage.setItem("pathdsp_user", JSON.stringify(data.user));
    setToken(data.access_token);
    setUser(data.user);
    return data.user;
  };

  const register = async (fullName, email, password, institution = "") => {
    const { data } = await api.post("/api/auth/register", {
      full_name: fullName,
      email,
      password,
      institution: institution || null,
    });
    return data;
  };

  const logout = async () => {
    try {
      if (token) {
        await api.post("/api/auth/logout");
      }
    } catch {
      // Ignore logout network error and clear local credentials
    } finally {
      clearSession();
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: Boolean(token && user),
        loading,
        login,
        register,
        logout,
        refreshProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

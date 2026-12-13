import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import axios from "axios";
import { api, getErrorMessage } from "../api";
import type { User } from "../types";

interface Credentials {
  email: string;
  password: string;
}

interface Registration extends Credentials {
  full_name: string;
  phone?: string;
}

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  error: string | null;
  login: (credentials: Credentials) => Promise<void>;
  register: (data: Registration) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const { data } = await api.get<User>("/auth/me");
      setUser(data);
    } catch (reason) {
      if (axios.isAxiosError(reason) && reason.response?.status === 401) {
        setUser(null);
        setError(null);
      } else if (axios.isAxiosError(reason)) {
        setUser(null);
        setError(getErrorMessage(reason));
      } else {
        setUser(null);
        setError(null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const login = useCallback(async (credentials: Credentials) => {
    const { data } = await api.post<User>("/auth/login", credentials);
    setUser(data);
  }, []);

  const register = useCallback(async (registration: Registration) => {
    const { data } = await api.post<User>("/auth/register", registration);
    setUser(data);
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      setUser(null);
    }
  }, []);

  const value = useMemo(
    () => ({ user, loading, error, login, register, logout, refresh }),
    [user, loading, error, login, register, logout, refresh],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}

import React, { createContext, useContext, useState, useEffect } from 'react';
import { apiUrl } from '../utils/api';

const AuthContext = createContext();

const getCachedUser = () => {
  try {
    const raw = localStorage.getItem('medikiosk_user');
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
};

const saveCachedUser = (userData) => {
  try {
    if (userData) {
      localStorage.setItem('medikiosk_user', JSON.stringify(userData));
    } else {
      localStorage.removeItem('medikiosk_user');
    }
  } catch {}
};

export const AuthProvider = ({ children }) => {
  const [token, setToken] = useState(() => localStorage.getItem('medikiosk_token'));
  const [user, setUser] = useState(() => (localStorage.getItem('medikiosk_token') ? getCachedUser() : null));
  const [loading, setLoading] = useState(() => Boolean(localStorage.getItem('medikiosk_token') && !getCachedUser()));

  useEffect(() => {
    if (!token) {
      setUser(null);
      saveCachedUser(null);
      setLoading(false);
      return;
    }

    let cancelled = false;
    let retryTimer = null;

    const verifySession = async (attempt = 0) => {
      try {
        const res = await fetch(apiUrl('/api/auth/me'), {
          headers: {
            'Authorization': `Bearer ${token}`
          }
        });
        if (cancelled) return;

        if (res.status === 401 || res.status === 403) {
          localStorage.removeItem('medikiosk_token');
          saveCachedUser(null);
          setToken(null);
          setUser(null);
          setLoading(false);
          return;
        }

        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }

        const data = await res.json();
        if (!cancelled && data?.user) {
          setUser(data.user);
          saveCachedUser(data.user);
        }
        if (!cancelled) setLoading(false);
      } catch {
        if (cancelled) return;
        // Preserve session across transient Render cold-starts or brief network blips on page refresh
        if (attempt < 1) {
          retryTimer = setTimeout(() => verifySession(attempt + 1), 1800);
          return;
        }
        if (!getCachedUser()) {
          localStorage.removeItem('medikiosk_token');
          setToken(null);
          setUser(null);
        }
        setLoading(false);
      }
    };

    verifySession(0);

    return () => {
      cancelled = true;
      if (retryTimer) clearTimeout(retryTimer);
    };
  }, [token]);

  const parseJsonSafe = async (res, fallbackMsg) => {
    const text = await res.text();
    if (!text) {
      if (!res.ok) throw new Error(`${fallbackMsg} (Server unavailable: HTTP ${res.status})`);
      return {};
    }
    try {
      return JSON.parse(text);
    } catch {
      throw new Error(`${fallbackMsg} (Invalid server response: HTTP ${res.status})`);
    }
  };

  const login = async (identifier, password) => {
    const res = await fetch(apiUrl('/api/auth/login'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: identifier, phone: identifier, username: identifier, password })
    });
    const data = await parseJsonSafe(res, 'Login failed');
    if (!res.ok) {
      throw new Error(data.error || 'Login failed');
    }
    localStorage.setItem('medikiosk_token', data.token);
    saveCachedUser(data.user);
    setToken(data.token);
    setUser(data.user);
    return data.user;
  };

  const register = async (userData) => {
    const res = await fetch(apiUrl('/api/auth/register'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(userData)
    });
    const data = await parseJsonSafe(res, 'Registration failed');
    if (!res.ok) {
      throw new Error(data.error || 'Registration failed');
    }
    localStorage.setItem('medikiosk_token', data.token);
    saveCachedUser(data.user);
    setToken(data.token);
    setUser(data.user);
    return data.user;
  };

  const logout = () => {
    localStorage.removeItem('medikiosk_token');
    saveCachedUser(null);
    setToken(null);
    setUser(null);
  };

  const updateProfile = async (profileData) => {
    if (!token) return;
    const res = await fetch(apiUrl('/api/auth/profile'), {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
      },
      body: JSON.stringify(profileData)
    });
    const data = await parseJsonSafe(res, 'Profile update failed');
    if (!res.ok) {
      throw new Error(data.error || 'Profile update failed');
    }
    saveCachedUser(data.user);
    setUser(data.user);
    return data.user;
  };

  return (
    <AuthContext.Provider value={{
      user,
      token,
      loading,
      login,
      register,
      logout,
      updateProfile,
      isAuthenticated: !!user,
      isAdmin: user?.role === 'admin',
      isDoctor: user?.role === 'doctor',
      isPatient: user?.role === 'patient'
    }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
